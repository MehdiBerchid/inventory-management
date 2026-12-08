<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="orderResult" class="confirmation" role="status">
      <div>
        <div class="confirmation-title">{{ t('restocking.orderPlaced', { number: orderResult.order_number }) }}</div>
        <div class="confirmation-detail">
          {{ t('restocking.orderSummary', {
            total: formatCurrency(orderResult.total_cost, currentCurrency),
            date: formatDate(orderResult.expected_delivery)
          }) }}
        </div>
      </div>
      <div class="confirmation-actions">
        <router-link to="/orders" class="btn btn-primary">{{ t('restocking.viewOrders') }}</router-link>
        <button type="button" class="btn btn-secondary" @click="orderResult = null">{{ t('restocking.dismiss') }}</button>
      </div>
    </div>
    <div v-if="orderError" class="error">{{ orderError }}</div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">{{ t('restocking.budget') }}</h3>
        <div class="budget-value">{{ formatCurrency(budget, currentCurrency) }}</div>
      </div>
      <input
        v-model.number="budget"
        type="range"
        min="0"
        max="100000"
        step="1000"
        class="budget-slider"
        :aria-label="t('restocking.budget')"
        @input="onBudgetInput"
      />
      <div class="slider-scale">
        <span>{{ formatCurrency(0, currentCurrency) }}</span>
        <span>{{ t('restocking.budgetHint') }}</span>
        <span>{{ formatCurrency(100000, currentCurrency) }}</span>
      </div>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else-if="recommendation">
      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.totalCost') }}</div>
          <div class="stat-value">{{ formatCurrency(recommendation.total_cost, currentCurrency) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.remainingBudget') }}</div>
          <div class="stat-value">{{ formatCurrency(recommendation.remaining_budget, currentCurrency) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.itemCount') }}</div>
          <div class="stat-value">{{ recommendation.items.length }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.leadTime') }}</div>
          <div class="stat-value">{{ t('restocking.days', { count: recommendation.lead_time_days }) }}</div>
        </div>
      </div>

      <div class="utilization">
        <div class="utilization-track">
          <div class="utilization-fill" :style="{ width: utilizationPercent + '%' }"></div>
        </div>
        <div class="utilization-label">{{ t('restocking.utilization', { percent: utilizationPercent }) }}</div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">
            {{ t('restocking.recommendations') }}
            <span v-if="refreshing" class="updating">{{ t('restocking.updating') }}</span>
          </h3>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="!canPlaceOrder"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="recommendation.items.length === 0" class="empty-state">
          {{ t('restocking.empty') }}
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="num">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in recommendation.items" :key="item.item_sku">
                <td><strong>{{ item.item_sku }}</strong></td>
                <td>{{ item.item_name }}</td>
                <td>
                  <span :class="['badge', item.trend]">{{ t(`trends.${item.trend}`) }}</span>
                </td>
                <td class="num">{{ item.quantity.toLocaleString() }}</td>
                <td class="num">{{ formatCurrency(item.unit_cost, currentCurrency) }}</td>
                <td class="num"><strong>{{ formatCurrency(item.line_total, currentCurrency) }}</strong></td>
                <td class="num">{{ t('restocking.days', { count: item.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

const DEBOUNCE_MS = 250

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale } = useI18n()

    const budget = ref(25000)
    const recommendation = ref(null)
    const loading = ref(true) // first load only; later refreshes keep the table visible
    const refreshing = ref(false)
    const error = ref(null)
    const submitting = ref(false)
    const orderResult = ref(null)
    const orderError = ref(null)

    let debounceTimer = null
    let requestCounter = 0

    const loadRecommendations = async () => {
      // Each request gets an id; only the latest one may write state, so a slow
      // earlier response can't overwrite the result for the current slider value.
      const requestId = ++requestCounter
      refreshing.value = true
      try {
        const data = await api.getRestockingRecommendations(budget.value)
        if (requestId !== requestCounter) return
        recommendation.value = data
        error.value = null
      } catch (err) {
        if (requestId !== requestCounter) return
        error.value = t('restocking.loadError', { message: err.response?.data?.detail || err.message })
        console.error('Load error:', err)
      } finally {
        if (requestId === requestCounter) {
          loading.value = false
          refreshing.value = false
        }
      }
    }

    // Debounce so dragging the slider doesn't fire a request per step; the
    // displayed value still updates live because v-model is bound directly.
    const onBudgetInput = () => {
      orderError.value = null
      clearTimeout(debounceTimer)
      debounceTimer = setTimeout(loadRecommendations, DEBOUNCE_MS)
    }

    const utilizationPercent = computed(() => {
      if (!recommendation.value || !recommendation.value.budget) return 0
      return Math.min(100, Math.round((recommendation.value.total_cost / recommendation.value.budget) * 100))
    })

    // Disabled while a refresh is pending so the order can't be placed for a
    // budget different from the recommendation on screen.
    const canPlaceOrder = computed(() =>
      !!recommendation.value && recommendation.value.items.length > 0 && !submitting.value && !refreshing.value
    )

    const placeOrder = async () => {
      if (!canPlaceOrder.value) return
      submitting.value = true
      orderError.value = null
      orderResult.value = null
      try {
        orderResult.value = await api.createRestockingOrder(budget.value)
      } catch (err) {
        orderError.value = t('restocking.orderError', { message: err.response?.data?.detail || err.message })
        console.error('Order error:', err)
      } finally {
        submitting.value = false
      }
    }

    const formatDate = (dateString) => {
      const date = new Date(dateString)
      if (isNaN(date.getTime())) return '-'
      return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    onMounted(loadRecommendations)
    onBeforeUnmount(() => clearTimeout(debounceTimer))

    return {
      t,
      currentCurrency,
      formatCurrency,
      formatDate,
      budget,
      recommendation,
      loading,
      refreshing,
      error,
      submitting,
      orderResult,
      orderError,
      utilizationPercent,
      canPlaceOrder,
      onBudgetInput,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-value {
  font-size: 2rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.budget-slider {
  width: 100%;
  accent-color: #3b82f6;
  cursor: pointer;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  margin-top: 0.5rem;
  font-size: 0.813rem;
  color: #64748b;
}

.utilization {
  margin-bottom: 1.5rem;
}

.utilization-track {
  height: 8px;
  background: #e2e8f0;
  border-radius: 4px;
  overflow: hidden;
}

.utilization-fill {
  height: 100%;
  background: #3b82f6;
  transition: width 0.2s ease;
}

.utilization-label {
  margin-top: 0.375rem;
  font-size: 0.813rem;
  color: #64748b;
}

.updating {
  margin-left: 0.75rem;
  font-size: 0.813rem;
  font-weight: 500;
  color: #64748b;
}

.num {
  text-align: right;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}

.btn {
  display: inline-block;
  padding: 0.5rem 1rem;
  border-radius: 6px;
  border: 1px solid transparent;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: background 0.2s;
}

.btn-primary {
  background: #0f172a;
  color: white;
}

.btn-primary:hover:not(:disabled) {
  background: #1e293b;
}

.btn-secondary {
  background: white;
  color: #0f172a;
  border-color: #e2e8f0;
}

.btn-secondary:hover {
  background: #f8fafc;
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.confirmation {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
  margin-bottom: 1.25rem;
  padding: 1rem 1.25rem;
  background: #d1fae5;
  border: 1px solid #10b981;
  border-radius: 10px;
}

.confirmation-title {
  font-weight: 700;
  color: #065f46;
}

.confirmation-detail {
  margin-top: 0.25rem;
  font-size: 0.875rem;
  color: #065f46;
}

.confirmation-actions {
  display: flex;
  gap: 0.5rem;
}
</style>

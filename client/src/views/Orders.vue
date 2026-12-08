<template>
  <div class="orders">
    <div class="page-header">
      <h2>{{ t('orders.title') }}</h2>
      <p>{{ t('orders.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="stats-grid">
        <div class="stat-card success">
          <div class="stat-label">{{ t('status.delivered') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Delivered').length }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('status.shipped') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Shipped').length }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('status.processing') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Processing').length }}</div>
        </div>
        <div class="stat-card danger">
          <div class="stat-label">{{ t('status.backordered') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Backordered').length }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('orders.allOrders') }} ({{ orders.length }})</h3>
        </div>
        <div class="table-container">
          <table class="orders-table">
            <thead>
              <tr>
                <th class="col-order-number">{{ t('orders.table.orderNumber') }}</th>
                <th class="col-customer">{{ t('orders.table.customer') }}</th>
                <th class="col-items">{{ t('orders.table.items') }}</th>
                <th class="col-status">{{ t('orders.table.status') }}</th>
                <th class="col-date">{{ t('orders.table.orderDate') }}</th>
                <th class="col-date">{{ t('orders.table.expectedDelivery') }}</th>
                <th class="col-value">{{ t('orders.table.totalValue') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="order in orders" :key="order.id">
                <td class="col-order-number"><strong>{{ order.order_number }}</strong></td>
                <td class="col-customer">{{ translateCustomerName(order.customer) }}</td>
                <td class="col-items">
                  <details class="items-details">
                    <summary class="items-summary">
                      <svg class="expand-icon" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
                        <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" />
                      </svg>
                      {{ t('orders.itemsCount', { count: order.items.length }) }}
                    </summary>
                    <div class="items-dropdown">
                      <div v-for="(item, idx) in order.items" :key="idx" class="item-entry">
                        <span class="item-name">{{ translateProductName(item.name) }}</span>
                        <span class="item-meta">{{ t('orders.quantity') }}: {{ item.quantity }} @ {{ currencySymbol }}{{ item.unit_price }}</span>
                      </div>
                    </div>
                  </details>
                </td>
                <td class="col-status">
                  <span :class="['badge', getOrderStatusClass(order.status)]">
                    {{ t(`status.${order.status.toLowerCase()}`) }}
                  </span>
                </td>
                <td class="col-date">{{ formatDate(order.order_date) }}</td>
                <td class="col-date">{{ formatDate(order.expected_delivery) }}</td>
                <td class="col-value"><strong>{{ currencySymbol }}{{ order.total_value.toLocaleString() }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Independent of the main orders list so a failure in either doesn't break the other -->
    <div class="card submitted-orders">
      <div class="card-header">
        <h3 class="card-title">{{ t('restocking.submittedOrders') }} ({{ restockingOrders.length }})</h3>
      </div>
      <div v-if="restockingLoading" class="loading">{{ t('common.loading') }}</div>
      <div v-else-if="restockingError" class="error">{{ restockingError }}</div>
      <div v-else-if="restockingOrders.length === 0" class="empty-state">{{ t('restocking.noSubmittedOrders') }}</div>
      <div v-else class="table-container">
        <table>
          <thead>
            <tr>
              <th>{{ t('orders.table.orderNumber') }}</th>
              <th>{{ t('restocking.submittedDate') }}</th>
              <th>{{ t('orders.table.items') }}</th>
              <th>{{ t('orders.table.totalValue') }}</th>
              <th>{{ t('restocking.leadTimeDays') }}</th>
              <th>{{ t('orders.table.expectedDelivery') }}</th>
              <th>{{ t('orders.table.status') }}</th>
            </tr>
          </thead>
          <tbody v-for="order in restockingOrders" :key="order.id">
            <tr>
              <td><strong>{{ order.order_number }}</strong></td>
              <td>{{ formatDate(order.created_date) }}</td>
              <td>
                <button type="button" class="expand-btn" :aria-expanded="isExpanded(order.id)" @click="toggleExpanded(order.id)">
                  <svg
                    :class="['expand-icon', { expanded: isExpanded(order.id) }]"
                    viewBox="0 0 16 16"
                    width="12"
                    height="12"
                    aria-hidden="true"
                  >
                    <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                  {{ t('orders.itemsCount', { count: order.items.length }) }}
                </button>
              </td>
              <td><strong>{{ formatCurrency(order.total_cost, currentCurrency) }}</strong></td>
              <td>{{ t('restocking.days', { count: order.lead_time_days }) }}</td>
              <td>{{ formatDate(order.expected_delivery) }}</td>
              <td><span class="badge info">{{ t('restocking.status.submitted') }}</span></td>
            </tr>
            <tr v-if="isExpanded(order.id)" class="line-items-row">
              <td colspan="7">
                <table class="line-items">
                  <thead>
                    <tr>
                      <th>{{ t('restocking.table.sku') }}</th>
                      <th>{{ t('restocking.table.itemName') }}</th>
                      <th>{{ t('restocking.table.quantity') }}</th>
                      <th>{{ t('restocking.table.unitCost') }}</th>
                      <th>{{ t('restocking.table.lineTotal') }}</th>
                      <th>{{ t('restocking.table.leadTime') }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="item in order.items" :key="item.item_sku">
                      <td>{{ item.item_sku }}</td>
                      <td>{{ item.item_name }}</td>
                      <td>{{ item.quantity.toLocaleString() }}</td>
                      <td>{{ formatCurrency(item.unit_cost, currentCurrency) }}</td>
                      <td>{{ formatCurrency(item.line_total, currentCurrency) }}</td>
                      <td>{{ t('restocking.days', { count: item.lead_time_days }) }}</td>
                    </tr>
                  </tbody>
                </table>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, onMounted, watch, computed } from 'vue'
import { api } from '../api'
import { useFilters } from '../composables/useFilters'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

export default {
  name: 'Orders',
  setup() {
    const { t, currentCurrency, currentLocale, translateProductName, translateCustomerName } = useI18n()

    const currencySymbol = computed(() => {
      return currentCurrency.value === 'JPY' ? '¥' : '$'
    })
    const loading = ref(true)
    const error = ref(null)
    const orders = ref([])

    // Use shared filters
    const {
      selectedPeriod,
      selectedLocation,
      selectedCategory,
      selectedStatus,
      getCurrentFilters
    } = useFilters()

    const loadOrders = async () => {
      try {
        loading.value = true
        const filters = getCurrentFilters()
        const fetchedOrders = await api.getOrders(filters)

        // Sort orders by order_date (earliest first)
        orders.value = fetchedOrders.sort((a, b) => {
          const dateA = new Date(a.order_date)
          const dateB = new Date(b.order_date)
          return dateA - dateB
        })
      } catch (err) {
        error.value = 'Failed to load orders: ' + err.message
      } finally {
        loading.value = false
      }
    }

    // Watch for filter changes and reload data
    watch([selectedPeriod, selectedLocation, selectedCategory, selectedStatus], () => {
      loadOrders()
    })

    const getOrdersByStatus = (status) => {
      return orders.value.filter(order => order.status === status)
    }

    const getOrderStatusClass = (status) => {
      const statusMap = {
        'Delivered': 'success',
        'Shipped': 'info',
        'Processing': 'warning',
        'Backordered': 'danger'
      }
      return statusMap[status] || 'info'
    }

    const formatDate = (dateString) => {
      const { currentLocale } = useI18n()
      const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
      return new Date(dateString).toLocaleDateString(locale, {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    // Restocking orders load separately so their failure can't break the main table
    const restockingOrders = ref([])
    const restockingLoading = ref(true)
    const restockingError = ref(null)
    const expandedIds = ref(new Set())

    const loadRestockingOrders = async () => {
      try {
        restockingOrders.value = await api.getRestockingOrders()
      } catch (err) {
        restockingError.value = t('restocking.submittedError', { message: err.message })
        console.error('Restocking orders load error:', err)
      } finally {
        restockingLoading.value = false
      }
    }

    const isExpanded = (id) => expandedIds.value.has(id)
    const toggleExpanded = (id) => {
      // Replace the Set so the ref change is detected
      const next = new Set(expandedIds.value)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      expandedIds.value = next
    }

    onMounted(() => {
      loadOrders()
      loadRestockingOrders()
    })

    return {
      t,
      loading,
      error,
      orders,
      getOrdersByStatus,
      getOrderStatusClass,
      formatDate,
      currencySymbol,
      translateProductName,
      translateCustomerName,
      currentCurrency,
      formatCurrency,
      restockingOrders,
      restockingLoading,
      restockingError,
      isExpanded,
      toggleExpanded
    }
  }
}
</script>

<style scoped>
/* Fixed table layout to prevent column shifting */
.orders-table {
  table-layout: fixed;
  width: 100%;
}

/* Column widths */
.col-order-number {
  width: 130px;
}

.col-customer {
  width: 180px;
}

.col-items {
  width: 200px;
}

.col-status {
  width: 130px;
}

.col-date {
  width: 140px;
}

.col-value {
  width: 120px;
}

/* Items details styling */
.items-details {
  position: relative;
}

.items-summary {
  cursor: pointer;
  color: #3b82f6;
  font-weight: 500;
  list-style: none;
  user-select: none;
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.items-summary::-webkit-details-marker {
  display: none;
}

/* <details> manages its own open state, so rotate via [open] rather than a class */
.items-details[open] .expand-icon {
  transform: rotate(90deg);
}

.items-summary:hover {
  color: #2563eb;
  text-decoration: underline;
}

/* Dropdown container */
.items-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  margin-top: 0.5rem;
  background: white;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
  padding: 0.75rem;
  z-index: 10;
  min-width: 300px;
  max-width: 400px;
}

.item-entry {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 0.5rem;
  border-bottom: 1px solid #f1f5f9;
}

.item-entry:last-child {
  border-bottom: none;
}

.item-name {
  font-size: 0.875rem;
  font-weight: 500;
  color: #0f172a;
}

.item-meta {
  font-size: 0.813rem;
  color: #64748b;
}

/* Restocking orders */
.submitted-orders {
  margin-top: 1.25rem;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}

.expand-btn {
  background: none;
  border: none;
  padding: 0;
  cursor: pointer;
  color: #3b82f6;
  font: inherit;
  font-weight: 500;
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}

.expand-icon {
  flex-shrink: 0;
  transition: transform 0.2s;
}

.expand-icon.expanded {
  transform: rotate(90deg);
}

.expand-btn:hover {
  color: #2563eb;
  text-decoration: underline;
}

.line-items-row > td {
  background: #f8fafc;
}

.line-items {
  width: 100%;
}
</style>

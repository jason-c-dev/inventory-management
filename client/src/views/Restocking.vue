<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card">
        <div class="budget-header">
          <span class="budget-label">{{ t('restocking.budget') }}</span>
          <span class="budget-value">{{ formatCurrency(budget, currentCurrency) }}</span>
        </div>

        <input
          type="range"
          class="budget-slider"
          min="0"
          :max="budgetMax"
          step="100"
          v-model.number="budget"
          @change="loadPlan(budget)"
        >

        <div class="budget-used-row">
          <span class="budget-used-label">{{ t('restocking.budgetUsed') }}</span>
        </div>
        <div class="budget-used-track">
          <div class="budget-used-fill" :style="{ width: budgetUsedPercent + '%' }"></div>
        </div>

        <div class="stats-grid">
          <div class="stat-card info">
            <div class="stat-label">{{ t('restocking.budget') }}</div>
            <div class="stat-value">{{ formatCurrency(budget, currentCurrency) }}</div>
          </div>
          <div class="stat-card success">
            <div class="stat-label">{{ t('restocking.plannedCost') }}</div>
            <div class="stat-value">{{ formatCurrency(plan ? plan.total_cost : 0, currentCurrency) }}</div>
          </div>
          <div class="stat-card">
            <div class="stat-label">{{ t('restocking.remainingBudget') }}</div>
            <div class="stat-value">{{ formatCurrency(plan ? plan.remaining_budget : 0, currentCurrency) }}</div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ selectedCount }})</h3>
          <button
            class="btn-primary"
            :disabled="!plan || plan.total_cost === 0"
            @click="showModal = true"
          >
            {{ t('restocking.placeOrder') }}
          </button>
        </div>

        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.item') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.demandGap') }}</th>
                <th>{{ t('restocking.table.recommendedQty') }}</th>
                <th>{{ t('restocking.table.orderQty') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.lineCost') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
                <th>{{ t('restocking.table.supplier') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in plan ? plan.items : []"
                :key="item.item_sku"
                :class="{ 'row-excluded': !item.selected }"
                :title="!item.selected ? t('restocking.notIncluded') : null"
              >
                <td><strong>{{ item.item_sku }}</strong></td>
                <td>{{ translateProductName(item.item_name) }}</td>
                <td>
                  <span :class="['badge', item.trend]">{{ t('trends.' + item.trend) }}</span>
                </td>
                <td>{{ item.demand_gap }}</td>
                <td>{{ item.recommended_quantity }}</td>
                <td><strong>{{ item.order_quantity }}</strong></td>
                <td>{{ formatCurrency(item.unit_cost, currentCurrency) }}</td>
                <td>{{ formatCurrency(item.line_cost, currentCurrency) }}</td>
                <td>{{ t('restocking.days', { n: item.lead_time_days }) }}</td>
                <td>{{ item.supplier }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <RestockOrderModal
      :is-open="showModal"
      :items="selectedItems"
      :total-cost="plan ? plan.total_cost : 0"
      @close="showModal = false"
      @order-placed="handleOrderPlaced"
    />
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'
import RestockOrderModal from '../components/RestockOrderModal.vue'

export default {
  name: 'Restocking',
  components: {
    RestockOrderModal
  },
  setup() {
    const { t, currentCurrency, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const refreshing = ref(false)

    const plan = ref(null)
    const budget = ref(0)
    const budgetMax = ref(0)
    const showModal = ref(false)

    const selectedItems = computed(() => {
      return plan.value ? plan.value.items.filter(i => i.selected) : []
    })

    const selectedCount = computed(() => selectedItems.value.length)

    const budgetUsedPercent = computed(() => {
      if (!plan.value || budget.value <= 0) return 0
      return Math.min(plan.value.total_cost / budget.value * 100, 100)
    })

    const loadPlan = async (targetBudget) => {
      try {
        if (!plan.value) {
          loading.value = true
        } else {
          refreshing.value = true
        }
        error.value = null

        const data = await api.getRestockingRecommendations(targetBudget)
        plan.value = data

        if (!budgetMax.value) {
          budgetMax.value = data.budget_max
        }
        budget.value = data.budget
      } catch (err) {
        error.value = 'Failed to load restocking recommendations: ' + err.message
      } finally {
        loading.value = false
        refreshing.value = false
      }
    }

    const handleOrderPlaced = () => {
      // Modal shows its own success state; nothing to reload on this page.
    }

    onMounted(() => loadPlan(undefined))

    return {
      t,
      currentCurrency,
      translateProductName,
      formatCurrency,
      loading,
      error,
      plan,
      budget,
      budgetMax,
      showModal,
      selectedItems,
      selectedCount,
      budgetUsedPercent,
      loadPlan,
      handleOrderPlaced
    }
  }
}
</script>

<style scoped>
.budget-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 0.75rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.budget-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.budget-slider {
  -webkit-appearance: none;
  width: 100%;
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
  margin-bottom: 1.25rem;
  outline: none;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #2563eb;
  cursor: pointer;
}

.budget-slider::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border: none;
  border-radius: 50%;
  background: #2563eb;
  cursor: pointer;
}

.budget-used-row {
  margin-bottom: 0.5rem;
}

.budget-used-label {
  font-size: 0.813rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.budget-used-track {
  width: 100%;
  height: 8px;
  border-radius: 4px;
  background: #e2e8f0;
  overflow: hidden;
  margin-bottom: 1.25rem;
}

.budget-used-fill {
  height: 100%;
  background: #16a34a;
  border-radius: 4px;
  transition: width 0.3s ease;
}

.btn-primary {
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 10px 20px;
  font-weight: 600;
  font-size: 0.875rem;
  cursor: pointer;
  transition: background 0.15s ease;
  font-family: inherit;
}

.btn-primary:hover:not(:disabled) {
  background: #1d4ed8;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.row-excluded {
  opacity: 0.45;
}
</style>

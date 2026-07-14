<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="isOpen" class="modal-overlay" @click="close">
        <div class="modal-container" @click.stop>
          <div class="modal-header">
            <h3 class="modal-title">
              {{ mode === 'confirm' ? t('restocking.modal.confirmTitle') : t('restocking.modal.successTitle') }}
            </h3>
            <button class="close-button" @click="close">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <path d="M15 5L5 15M5 5L15 15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
              </svg>
            </button>
          </div>

          <div class="modal-body">
            <template v-if="mode === 'confirm'">
              <h4 class="section-label">{{ t('restocking.modal.itemsSummary') }}</h4>
              <div class="items-list">
                <div v-for="item in items" :key="item.item_sku" class="item-row">
                  <div class="item-info">
                    <div class="item-name">{{ translateProductName(item.item_name) }}</div>
                    <div class="item-detail">
                      {{ item.order_quantity }} × {{ formatCurrency(item.unit_cost, currentCurrency) }}
                    </div>
                  </div>
                  <div class="item-line-cost">{{ formatCurrency(item.line_cost, currentCurrency) }}</div>
                </div>
              </div>

              <div class="total-row">
                <span>{{ t('restocking.modal.total') }}</span>
                <span class="total-value">{{ formatCurrency(totalCost, currentCurrency) }}</span>
              </div>

              <div class="delivery-note">
                {{ t('restocking.modal.estimatedDelivery', { n: maxLeadTime }) }}
              </div>

              <div v-if="errorMessage" class="error-message">{{ errorMessage }}</div>
            </template>

            <template v-else>
              <div class="success-content">
                <div class="success-icon">
                  <svg width="48" height="48" viewBox="0 0 48 48" fill="none">
                    <circle cx="24" cy="24" r="24" fill="#16a34a"/>
                    <path d="M14 24L21 31L34 17" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
                  </svg>
                </div>
                <p class="success-message">{{ t('restocking.modal.orderPlacedMessage') }}</p>

                <div class="success-details">
                  <div class="success-row">
                    <span class="success-label">{{ t('restocking.modal.orderNumber') }}</span>
                    <span class="success-value bold">{{ placedOrder.order_number }}</span>
                  </div>
                  <div class="success-row">
                    <span class="success-label">{{ t('restocking.modal.expectedDelivery') }}</span>
                    <span class="success-value">{{ formatDate(placedOrder.expected_delivery) }}</span>
                  </div>
                  <div class="success-row">
                    <span class="success-label">{{ t('restocking.modal.total') }}</span>
                    <span class="success-value bold">{{ formatCurrency(placedOrder.total_value, currentCurrency) }}</span>
                  </div>
                </div>
              </div>
            </template>
          </div>

          <div class="modal-footer">
            <template v-if="mode === 'confirm'">
              <button class="btn-secondary" @click="close">{{ t('restocking.modal.cancel') }}</button>
              <button class="btn-primary" :disabled="submitting" @click="confirmOrder">
                {{ t('restocking.modal.confirm') }}
              </button>
            </template>
            <template v-else>
              <button class="btn-secondary" @click="close">{{ t('restocking.modal.close') }}</button>
              <button class="btn-primary" @click="viewOrders">{{ t('restocking.modal.viewOrders') }}</button>
            </template>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

const { t, currentCurrency, translateProductName, currentLocale } = useI18n()
const router = useRouter()

const props = defineProps({
  isOpen: {
    type: Boolean,
    default: false
  },
  items: {
    type: Array,
    default: () => []
  },
  totalCost: {
    type: Number,
    default: 0
  }
})

const emit = defineEmits(['close', 'order-placed'])

const mode = ref('confirm')
const submitting = ref(false)
const errorMessage = ref(null)
const placedOrder = ref(null)

watch(() => props.isOpen, (v) => {
  if (v) {
    mode.value = 'confirm'
    errorMessage.value = null
    submitting.value = false
  }
})

const maxLeadTime = computed(() => {
  return Math.max(...props.items.map(i => i.lead_time_days), 0)
})

const close = () => {
  emit('close')
}

const confirmOrder = async () => {
  submitting.value = true
  errorMessage.value = null
  try {
    const result = await api.createRestockOrder({
      items: props.items.map(i => ({ item_sku: i.item_sku, quantity: i.order_quantity }))
    })
    placedOrder.value = result
    mode.value = 'success'
    emit('order-placed', result)
  } catch (err) {
    errorMessage.value = t('restocking.modal.errorMessage')
  } finally {
    submitting.value = false
  }
}

const viewOrders = () => {
  router.push('/orders')
  emit('close')
}

const formatDate = (dateString) => {
  if (!dateString) return 'N/A'
  const date = new Date(dateString)
  if (isNaN(date.getTime())) return 'N/A'
  return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  })
}
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2000;
  padding: 1rem;
}

.modal-container {
  background: white;
  border-radius: 12px;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15);
  max-width: 600px;
  width: 100%;
  max-height: 90vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.5rem;
  border-bottom: 1px solid #e2e8f0;
}

.modal-title {
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.close-button {
  background: none;
  border: none;
  color: #64748b;
  cursor: pointer;
  padding: 0.5rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  transition: all 0.15s ease;
}

.close-button:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 2rem;
}

.section-label {
  font-size: 0.813rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
  margin: 0 0 1rem 0;
}

.items-list {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  margin-bottom: 1rem;
}

.item-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.75rem;
  background: #f8fafc;
  border-radius: 8px;
  gap: 1rem;
}

.item-info {
  min-width: 0;
}

.item-name {
  font-size: 0.938rem;
  font-weight: 500;
  color: #0f172a;
}

.item-detail {
  font-size: 0.813rem;
  color: #64748b;
  margin-top: 0.125rem;
}

.item-line-cost {
  font-weight: 700;
  color: #0f172a;
  flex-shrink: 0;
}

.total-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1rem 0.75rem;
  border-top: 2px solid #e2e8f0;
  font-size: 1rem;
  font-weight: 700;
  color: #0f172a;
}

.total-value {
  font-size: 1.25rem;
  color: #2563eb;
}

.delivery-note {
  margin-top: 0.75rem;
  font-size: 0.875rem;
  color: #64748b;
}

.error-message {
  margin-top: 1rem;
  padding: 0.75rem 1rem;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 8px;
  color: #dc2626;
  font-size: 0.875rem;
}

.success-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 1rem 0;
}

.success-icon {
  margin-bottom: 1.25rem;
}

.success-message {
  font-size: 1rem;
  color: #334155;
  margin-bottom: 1.5rem;
}

.success-details {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  background: #f8fafc;
  border-radius: 8px;
  padding: 1.25rem;
}

.success-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.success-label {
  font-size: 0.875rem;
  color: #64748b;
}

.success-value {
  font-size: 0.938rem;
  color: #0f172a;
}

.success-value.bold {
  font-weight: 700;
}

.modal-footer {
  padding: 1.5rem;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 0.75rem;
}

.btn-secondary {
  padding: 0.625rem 1.25rem;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  font-weight: 500;
  font-size: 0.875rem;
  color: #334155;
  cursor: pointer;
  transition: all 0.15s ease;
  font-family: inherit;
}

.btn-secondary:hover {
  background: #e2e8f0;
  border-color: #cbd5e1;
}

.btn-primary {
  padding: 0.625rem 1.25rem;
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 8px;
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

/* Modal transition animations */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-active .modal-container,
.modal-leave-active .modal-container {
  transition: transform 0.2s ease;
}

.modal-enter-from .modal-container,
.modal-leave-to .modal-container {
  transform: scale(0.95);
}
</style>

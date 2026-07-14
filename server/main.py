import math
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
from pydantic import BaseModel
from mock_data import inventory_items, orders, demand_forecasts, backlog_items, spending_summary, monthly_spending, category_spending, recent_transactions, purchase_orders

app = FastAPI(title="Factory Inventory Management System")

# Quarter mapping for date filtering
QUARTER_MAP = {
    'Q1-2025': ['2025-01', '2025-02', '2025-03'],
    'Q2-2025': ['2025-04', '2025-05', '2025-06'],
    'Q3-2025': ['2025-07', '2025-08', '2025-09'],
    'Q4-2025': ['2025-10', '2025-11', '2025-12']
}

def filter_by_month(items: list, month: Optional[str]) -> list:
    """Filter items by month/quarter based on order_date field"""
    if not month or month == 'all':
        return items

    if month.startswith('Q'):
        # Handle quarters
        if month in QUARTER_MAP:
            months = QUARTER_MAP[month]
            return [item for item in items if any(m in item.get('order_date', '') for m in months)]
    else:
        # Direct month match
        return [item for item in items if month in item.get('order_date', '')]

    return items

def apply_filters(items: list, warehouse: Optional[str] = None, category: Optional[str] = None,
                 status: Optional[str] = None) -> list:
    """Apply common filters to a list of items"""
    filtered = items

    if warehouse and warehouse != 'all':
        filtered = [item for item in filtered if item.get('warehouse') == warehouse]

    if category and category != 'all':
        filtered = [item for item in filtered if item.get('category', '').lower() == category.lower()]

    if status and status != 'all':
        filtered = [item for item in filtered if item.get('status', '').lower() == status.lower()]

    return filtered

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Data models
class InventoryItem(BaseModel):
    id: str
    sku: str
    name: str
    category: str
    warehouse: str
    quantity_on_hand: int
    reorder_point: int
    unit_cost: float
    location: str
    last_updated: str

class Order(BaseModel):
    id: str
    order_number: str
    customer: str
    items: List[dict]
    status: str
    order_date: str
    expected_delivery: str
    total_value: float
    actual_delivery: Optional[str] = None
    warehouse: Optional[str] = None
    category: Optional[str] = None

class DemandForecast(BaseModel):
    id: str
    item_sku: str
    item_name: str
    current_demand: int
    forecasted_demand: int
    trend: str
    period: str
    unit_cost: float
    lead_time_days: int
    supplier: str

class BacklogItem(BaseModel):
    id: str
    order_id: str
    item_sku: str
    item_name: str
    quantity_needed: int
    quantity_available: int
    days_delayed: int
    priority: str
    has_purchase_order: Optional[bool] = False

class PurchaseOrder(BaseModel):
    id: str
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    status: str
    created_date: str
    notes: Optional[str] = None

class CreatePurchaseOrderRequest(BaseModel):
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    notes: Optional[str] = None

class RestockRecommendation(BaseModel):
    item_sku: str
    item_name: str
    trend: str
    current_demand: int
    forecasted_demand: int
    demand_gap: int
    recommended_quantity: int
    order_quantity: int
    unit_cost: float
    line_cost: float
    lead_time_days: int
    supplier: str
    score: float
    selected: bool

class RestockingPlan(BaseModel):
    budget: float
    budget_max: float
    total_cost: float
    remaining_budget: float
    items: List[RestockRecommendation]

class RestockOrderItemRequest(BaseModel):
    item_sku: str
    quantity: int

class CreateRestockOrderRequest(BaseModel):
    items: List[RestockOrderItemRequest]

# API endpoints
@app.get("/")
def root():
    return {"message": "Factory Inventory Management System API", "version": "1.0.0"}

@app.get("/api/inventory", response_model=List[InventoryItem])
def get_inventory(
    warehouse: Optional[str] = None,
    category: Optional[str] = None
):
    """Get all inventory items with optional filtering"""
    return apply_filters(inventory_items, warehouse, category)

@app.get("/api/inventory/{item_id}", response_model=InventoryItem)
def get_inventory_item(item_id: str):
    """Get a specific inventory item"""
    item = next((item for item in inventory_items if item["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@app.get("/api/orders", response_model=List[Order])
def get_orders(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get all orders with optional filtering"""
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)
    return filtered_orders

@app.get("/api/orders/{order_id}", response_model=Order)
def get_order(order_id: str):
    """Get a specific order"""
    order = next((order for order in orders if order["id"] == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@app.get("/api/demand", response_model=List[DemandForecast])
def get_demand_forecasts():
    """Get demand forecasts"""
    return demand_forecasts

# Restocking

TREND_WEIGHTS = {'increasing': 3, 'stable': 2, 'decreasing': 1}

def compute_restocking_plan(budget: Optional[float]) -> dict:
    """Build a budget-constrained restocking plan from demand forecasts.

    Urgency-weighted greedy: items are scored by trend and relative demand
    gap, then filled highest-score first. Partial quantities are allowed
    (min 1 unit) and items that don't fit are skipped rather than stopping,
    so cheaper low-score items can absorb leftover budget.
    """
    scored = []
    for forecast in demand_forecasts:
        demand_gap = forecast['forecasted_demand'] - forecast['current_demand']
        # Demand gap plus 10% safety stock, so stable/decreasing items
        # still get a small replenishment quantity
        recommended_quantity = max(demand_gap, 0) + math.ceil(0.10 * forecast['forecasted_demand'])
        score = TREND_WEIGHTS.get(forecast['trend'], 1) * (
            1 + max(demand_gap, 0) / max(forecast['current_demand'], 1)
        )
        scored.append({
            'item_sku': forecast['item_sku'],
            'item_name': forecast['item_name'],
            'trend': forecast['trend'],
            'current_demand': forecast['current_demand'],
            'forecasted_demand': forecast['forecasted_demand'],
            'demand_gap': demand_gap,
            'recommended_quantity': recommended_quantity,
            'unit_cost': forecast['unit_cost'],
            'lead_time_days': forecast['lead_time_days'],
            'supplier': forecast['supplier'],
            'score': round(score, 4),
        })

    scored.sort(key=lambda r: (-r['score'], -r['demand_gap'], r['item_sku']))

    full_cost = sum(r['recommended_quantity'] * r['unit_cost'] for r in scored)
    budget_max = math.ceil(full_cost / 1000) * 1000
    effective_budget = budget_max if budget is None else budget

    remaining = effective_budget
    total_cost = 0.0
    for rec in scored:
        affordable = math.floor(remaining / rec['unit_cost']) if rec['unit_cost'] > 0 else 0
        order_quantity = min(rec['recommended_quantity'], affordable)
        if order_quantity >= 1:
            line_cost = round(order_quantity * rec['unit_cost'], 2)
            remaining -= line_cost
            total_cost += line_cost
        else:
            order_quantity = 0
            line_cost = 0.0
        rec['order_quantity'] = order_quantity
        rec['line_cost'] = line_cost
        rec['selected'] = order_quantity > 0

    return {
        'budget': round(effective_budget, 2),
        'budget_max': budget_max,
        'total_cost': round(total_cost, 2),
        'remaining_budget': round(effective_budget - total_cost, 2),
        'items': scored,
    }

@app.get("/api/restocking/recommendations", response_model=RestockingPlan)
def get_restocking_recommendations(budget: Optional[float] = Query(default=None, ge=0)):
    """Get budget-constrained restocking recommendations from demand forecasts"""
    return compute_restocking_plan(budget)

@app.post("/api/restocking/orders", response_model=Order, status_code=201)
def create_restock_order(request: CreateRestockOrderRequest):
    """Create a restocking order and add it to the orders list"""
    if not request.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item")

    forecasts_by_sku = {f['item_sku']: f for f in demand_forecasts}
    order_items = []
    for item in request.items:
        forecast = forecasts_by_sku.get(item.item_sku)
        if not forecast:
            raise HTTPException(status_code=400, detail=f"Unknown item SKU: {item.item_sku}")
        if item.quantity < 1:
            raise HTTPException(status_code=400, detail=f"Quantity for {item.item_sku} must be at least 1")
        # Prices always come from the forecast data, never from the client
        order_items.append({
            'sku': forecast['item_sku'],
            'name': forecast['item_name'],
            'quantity': item.quantity,
            'unit_price': forecast['unit_cost'],
            'lead_time_days': forecast['lead_time_days'],
        })

    next_id = max((int(o['id']) for o in orders), default=0) + 1
    next_number = max((int(o['order_number'].rsplit('-', 1)[-1]) for o in orders), default=0) + 1
    max_lead_time = max(i['lead_time_days'] for i in order_items)
    now = datetime.now()

    new_order = {
        'id': str(next_id),
        'order_number': f"ORD-2025-{next_number:04d}",
        'customer': 'Internal Restocking',
        'items': order_items,
        'status': 'Submitted',
        'order_date': now.strftime('%Y-%m-%dT%H:%M:%S'),
        'expected_delivery': (now + timedelta(days=max_lead_time)).strftime('%Y-%m-%dT%H:%M:%S'),
        'total_value': round(sum(i['quantity'] * i['unit_price'] for i in order_items), 2),
        'actual_delivery': None,
        'warehouse': None,
        'category': None,
    }

    # Append in place so the shared list imported by other endpoints sees it
    orders.append(new_order)
    return new_order

@app.get("/api/backlog", response_model=List[BacklogItem])
def get_backlog():
    """Get backlog items with purchase order status"""
    # Add has_purchase_order flag to each backlog item
    result = []
    for item in backlog_items:
        item_dict = dict(item)
        # Check if this backlog item has a purchase order
        has_po = any(po["backlog_item_id"] == item["id"] for po in purchase_orders)
        item_dict["has_purchase_order"] = has_po
        result.append(item_dict)
    return result

@app.get("/api/dashboard/summary")
def get_dashboard_summary(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get summary statistics for dashboard with optional filtering"""
    # Filter inventory
    filtered_inventory = apply_filters(inventory_items, warehouse, category)

    # Filter orders
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)

    total_inventory_value = sum(item["quantity_on_hand"] * item["unit_cost"] for item in filtered_inventory)
    low_stock_items = len([item for item in filtered_inventory if item["quantity_on_hand"] <= item["reorder_point"]])
    pending_orders = len([order for order in filtered_orders if order["status"] in ["Processing", "Backordered"]])
    total_backlog_items = len(backlog_items)

    return {
        "total_inventory_value": round(total_inventory_value, 2),
        "low_stock_items": low_stock_items,
        "pending_orders": pending_orders,
        "total_backlog_items": total_backlog_items,
        "total_orders_value": sum(order["total_value"] for order in filtered_orders)
    }

@app.get("/api/spending/summary")
def get_spending_summary():
    """Get spending summary statistics"""
    return spending_summary

@app.get("/api/spending/monthly")
def get_monthly_spending():
    """Get monthly spending breakdown"""
    return monthly_spending

@app.get("/api/spending/categories")
def get_category_spending():
    """Get spending by category"""
    return category_spending

@app.get("/api/spending/transactions")
def get_recent_transactions():
    """Get recent transactions"""
    return recent_transactions

@app.get("/api/reports/quarterly")
def get_quarterly_reports():
    """Get quarterly performance reports"""
    # Calculate quarterly statistics from orders
    quarters = {}

    for order in orders:
        order_date = order.get('order_date', '')
        # Determine quarter
        if '2025-01' in order_date or '2025-02' in order_date or '2025-03' in order_date:
            quarter = 'Q1-2025'
        elif '2025-04' in order_date or '2025-05' in order_date or '2025-06' in order_date:
            quarter = 'Q2-2025'
        elif '2025-07' in order_date or '2025-08' in order_date or '2025-09' in order_date:
            quarter = 'Q3-2025'
        elif '2025-10' in order_date or '2025-11' in order_date or '2025-12' in order_date:
            quarter = 'Q4-2025'
        else:
            continue

        if quarter not in quarters:
            quarters[quarter] = {
                'quarter': quarter,
                'total_orders': 0,
                'total_revenue': 0,
                'delivered_orders': 0,
                'avg_order_value': 0
            }

        quarters[quarter]['total_orders'] += 1
        quarters[quarter]['total_revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            quarters[quarter]['delivered_orders'] += 1

    # Calculate averages and fulfillment rate
    result = []
    for q, data in quarters.items():
        if data['total_orders'] > 0:
            data['avg_order_value'] = round(data['total_revenue'] / data['total_orders'], 2)
            data['fulfillment_rate'] = round((data['delivered_orders'] / data['total_orders']) * 100, 1)
        result.append(data)

    # Sort by quarter
    result.sort(key=lambda x: x['quarter'])
    return result

@app.get("/api/reports/monthly-trends")
def get_monthly_trends():
    """Get month-over-month trends"""
    months = {}

    for order in orders:
        order_date = order.get('order_date', '')
        if not order_date:
            continue

        # Extract month (format: YYYY-MM-DD)
        month = order_date[:7]  # Gets YYYY-MM

        if month not in months:
            months[month] = {
                'month': month,
                'order_count': 0,
                'revenue': 0,
                'delivered_count': 0
            }

        months[month]['order_count'] += 1
        months[month]['revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            months[month]['delivered_count'] += 1

    # Convert to list and sort
    result = list(months.values())
    result.sort(key=lambda x: x['month'])
    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)

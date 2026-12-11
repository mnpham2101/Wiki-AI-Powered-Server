// Mock source file for Phase 3 language chunking tests. Not a test module.

class MoonberryCart {
  constructor(customerId) {
    this.customerId = customerId;
    this.items = [];
  }

  addItem(sku, quantity) {
    this.items.push({ sku, quantity });
  }

  itemCount() {
    return this.items.reduce((sum, item) => sum + item.quantity, 0);
  }
}

function applyMoonberryCoupon(total, couponCode) {
  if (couponCode === "MOON10") {
    return total * 0.9;
  }
  return total;
}

const shippingFee = (itemCount) => (itemCount >= 5 ? 0 : 4.5);

function checkoutSummary(cart, total) {
  return `Cart ${cart.customerId}: ${cart.itemCount()} items, ${total} crowns`;
}

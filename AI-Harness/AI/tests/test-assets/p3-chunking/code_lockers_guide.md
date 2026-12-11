# Pebble Post Parcel Lockers Integration Guide

Pebble Post runs 240 parcel lockers in Ferngate. This guide shows how a shop reserves a locker and prints the pickup code for the customer.

![Locker wall layout](images/locker-wall.png)

Reserve a locker from the shop server with Python. The function returns the locker number or None when the wall is full.

```python
def reserve_locker(wall, parcel_size):
    for locker in wall.lockers:
        if locker.is_free and locker.size >= parcel_size:
            locker.is_free = False
            return locker.number
    return None
```

Show the pickup code on the shop website with JavaScript. Codes always start with the letters PB.

```javascript
function formatPickupCode(lockerNumber, pin) {
  const padded = String(lockerNumber).padStart(3, "0");
  return `PB-${padded}-${pin}`;
}
```

A code expires after 72 hours. Expired parcels return to the Pebble Post depot on Quarry Road.

"""Mock source file for Phase 3 language chunking tests. Not a test module."""
from dataclasses import dataclass


@dataclass
class SeedPacket:
    sku: str
    variety: str
    grams: int
    price_crowns: float


class GreenhouseInventory:
    """Stock of seed packets at the Thornfield Greenhouse shop."""

    def __init__(self):
        self.packets = {}

    def add_packet(self, packet):
        self.packets[packet.sku] = packet

    def remove_packet(self, sku):
        return self.packets.pop(sku, None)

    def total_grams(self):
        return sum(p.grams for p in self.packets.values())


def restock_alert(inventory, minimum_grams=500):
    """Return True when the greenhouse holds less seed than the minimum."""
    return inventory.total_grams() < minimum_grams


def price_with_vat(packet, vat_rate=0.25):
    return round(packet.price_crowns * (1 + vat_rate), 2)

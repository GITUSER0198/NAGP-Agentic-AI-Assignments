"""Put every booking back to the seed file (deletes data/bookings.state.json)."""

from concierge.mcp_server.store import BookingStore

if __name__ == "__main__":
    changed = BookingStore().reset()
    print("Demo data reset to the seed file." if changed else "Demo data was already at the seed values.")

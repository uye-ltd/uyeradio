import asyncio

from app.services.events import Broadcaster


async def test_every_listener_gets_the_items() -> None:
    broadcaster = Broadcaster[int]()
    first, second = broadcaster.subscribe(), broadcaster.subscribe()

    broadcaster.publish(1)

    assert await first.get() == 1
    assert await second.get() == 1


async def test_a_slow_listener_is_dropped_without_delaying_others() -> None:
    broadcaster = Broadcaster[int](queue_size=2)
    slow, fast = broadcaster.subscribe(), broadcaster.subscribe()

    received = []
    for item in range(3):
        broadcaster.publish(item)
        received.append(await fast.get())

    assert received == [0, 1, 2]
    assert broadcaster.size == 1
    assert await slow.get() is None
    assert await slow.get() is None


async def test_close_wakes_waiting_listeners() -> None:
    broadcaster = Broadcaster[int]()
    subscription = broadcaster.subscribe()
    waiting = asyncio.create_task(subscription.get())
    await asyncio.sleep(0)

    broadcaster.close()

    assert await waiting is None
    assert broadcaster.size == 0
    assert await broadcaster.subscribe().get() is None


def test_unsubscribing_twice_is_harmless() -> None:
    broadcaster = Broadcaster[int]()
    subscription = broadcaster.subscribe()

    broadcaster.unsubscribe(subscription)
    broadcaster.unsubscribe(subscription)

    assert broadcaster.size == 0

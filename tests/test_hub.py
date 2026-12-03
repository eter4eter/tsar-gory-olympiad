import asyncio

from app.web.hub import Hub


async def test_publish_reaches_subscriber():
    hub = Hub()
    queue = hub.subscribe("screen")
    hub.publish("screen", {"phase": "work"})
    assert await asyncio.wait_for(queue.get(), timeout=1) == {"phase": "work"}


async def test_publish_isolated_by_role():
    hub = Hub()
    screen = hub.subscribe("screen")
    master = hub.subscribe("master")
    hub.publish("master", {"phase": "collect"})
    assert screen.empty()
    assert await asyncio.wait_for(master.get(), timeout=1) == {"phase": "collect"}

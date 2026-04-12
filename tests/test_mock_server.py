import aiohttp


def test_mock_server_auth_gql_and_stream_with_bearer(running_mock_server):
    async def scenario():
        headers = {
            "Authorization": "OAuth token-1",
            "X-Viewer-Login": "viewer01",
            "Client-Id": "x",
            "Client-Session-Id": "session-1",
            "X-Device-Id": "device-1",
            "Client-Version": "stable",
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{running_mock_server['http']}/oauth2/validate", headers=headers) as r:
                assert r.status == 200
                payload = await r.json()
                assert payload["user_id"] == "u-01"

            async with session.post(
                f"{running_mock_server['http']}/gql",
                headers=headers,
                json={
                    "operationName": "GetIDFromLogin",
                    "variables": {"login": "demo_channel"},
                    "extensions": {"persistedQuery": {"version": 1, "sha256Hash": "94e82a7b1e3c21e186daa73ee2afc4b8f23bade1fbbff6fe8ac133f50a2f58ca"}},
                },
            ) as r:
                data = await r.json()
                channel_id = data["data"]["user"]["id"]
                assert channel_id.startswith("channel-")

            async with session.post(
                f"{running_mock_server['http']}/gql",
                headers=headers,
                json={
                    "operationName": "VideoPlayerStreamInfoOverlayChannel",
                    "variables": {"channel": "demo_channel"},
                    "extensions": {"persistedQuery": {"version": 1, "sha256Hash": "198492e0857f6aedead9665c81c5a06d67b25b58034649687124083ff288597d"}},
                },
            ) as r:
                stream = await r.json()
                assert stream["data"]["user"]["stream"]["id"].startswith("stream-")

    import asyncio

    asyncio.run(scenario())


def test_mock_server_auth_with_cookie(running_mock_server):
    async def scenario():
        headers = {
            "X-Viewer-Login": "viewer01",
            "Client-Id": "x",
            "Client-Session-Id": "session-1",
            "X-Device-Id": "device-1",
            "Client-Version": "stable",
        }
        cookies = {"auth-token": "cookie-1"}
        async with aiohttp.ClientSession(cookies=cookies) as session:
            async with session.get(f"{running_mock_server['http']}/oauth2/validate", headers=headers) as r:
                assert r.status == 200

    import asyncio

    asyncio.run(scenario())

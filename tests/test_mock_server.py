import aiohttp


async def test_mock_server_auth_gql_and_stream_with_bearer(running_mock_server):
    headers = {"Authorization": "OAuth token-1", "X-Viewer-Login": "viewer01", "Client-Id": "x"}
    async with aiohttp.ClientSession() as session:
        async with session.get(f"{running_mock_server['http']}/oauth2/validate", headers=headers) as r:
            assert r.status == 200

        async with session.post(
            f"{running_mock_server['http']}/gql",
            headers=headers,
            json={"operationName": "ChannelShell", "variables": {"login": "demo_channel"}},
        ) as r:
            data = await r.json()
            channel_id = data["data"]["userOrError"]["id"]
            assert channel_id.startswith("channel-")

        async with session.post(
            f"{running_mock_server['http']}/gql",
            headers=headers,
            json={"operationName": "PlaybackAccessToken", "variables": {"channelID": channel_id}},
        ) as r:
            stream = await r.json()
            assert stream["data"]["stream"]["id"].startswith("stream-")


async def test_mock_server_auth_with_cookie(running_mock_server):
    headers = {"X-Viewer-Login": "viewer01", "Client-Id": "x"}
    cookies = {"auth-token": "cookie-1"}
    async with aiohttp.ClientSession(cookies=cookies) as session:
        async with session.get(f"{running_mock_server['http']}/oauth2/validate", headers=headers) as r:
            assert r.status == 200

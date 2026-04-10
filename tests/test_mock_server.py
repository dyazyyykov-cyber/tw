import aiohttp


async def test_mock_server_auth_and_stream(running_mock_server):
    headers = {"Authorization": "Bearer token-1", "X-Username": "viewer01"}
    async with aiohttp.ClientSession() as session:
        async with session.post(f"{running_mock_server['http']}/auth/validate", headers=headers) as r:
            assert r.status == 200

        async with session.get(f"{running_mock_server['http']}/channels/demo_channel", headers=headers) as r:
            data = await r.json()
            assert data["channel_id"].startswith("channel-")

        async with session.get(f"{running_mock_server['http']}/streams/{data['channel_id']}", headers=headers) as r:
            stream = await r.json()
            assert stream["is_live"] is True

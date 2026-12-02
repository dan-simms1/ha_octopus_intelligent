"""v2.2.5: an unbuildable Octopus schema must not stop the integration."""
import asyncio
import sys
import types
from importlib import util as importlib_util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "octopus_intelligent"


class _FakeClient:
    made = []

    def __init__(self, transport=None, fetch_schema_from_transport=False):
        self.fetch_schema = fetch_schema_from_transport
        _FakeClient.made.append(fetch_schema_from_transport)

    async def __aenter__(self):
        if self.fetch_schema:
            raise TypeError("deprecated locations must be specified as a collection of DirectiveLocation enum values.")
        return self

    async def __aexit__(self, *a):
        return False

    async def execute(self, query, variable_values=None, operation_name=None):
        return {"obtainKrakenToken": {"token": "t"}}


def _load():
    gql = types.ModuleType("gql")
    gql.Client = _FakeClient
    gql.gql = lambda q: q
    aio = types.ModuleType("gql.transport.aiohttp")
    aio.AIOHTTPTransport = lambda url=None, headers=None: object()
    graphql = types.ModuleType("graphql")
    for n in ("GraphQLInputObjectType", "GraphQLNonNull", "GraphQLObjectType"):
        setattr(graphql, n, type(n, (), {}))
    graphql.get_named_type = lambda t: t
    sys.modules.update({"gql": gql, "gql.transport": types.ModuleType("gql.transport"),
                        "gql.transport.aiohttp": aio, "graphql": graphql})
    spec = importlib_util.spec_from_file_location("oi_graphql_client", ROOT / "graphql_client.py")
    mod = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_falls_back_to_no_schema_when_it_cannot_be_built():
    mod = _load()
    client = mod.OctopusEnergyGraphQLClient("key")
    _FakeClient.made.clear()

    async def work(session):
        return "ok"

    result = asyncio.run(client._OctopusEnergyGraphQLClient__async_execute_with_session(work))
    assert result == "ok"
    assert client._fetch_schema is False
    assert _FakeClient.made[-1] is False          # the retry ran without the schema


def test_a_request_error_does_not_turn_the_schema_off():
    mod = _load()
    assert mod._is_schema_error(TypeError("x"))
    assert mod._is_schema_error(Exception("... DirectiveLocation ..."))
    assert not mod._is_schema_error(Exception("KT-CT-4340 Unable to fetch planned dispatches"))

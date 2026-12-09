"""Local JSON adapter for the existing Browser Use MCP smoke test."""
import asyncio
import json
import sys

CODE = 'new_tab("https://example.com")\nwait_for_load()\nprint(page_info())'


def dispatch(req, run):
    if req == {'action': 'health'}:
        return {'ok': True, 'adapter': 'waris-json-v1', 'browser_verified': False}
    if req != {'action': 'open', 'url': 'https://example.com'}:
        return {'ok': False, 'error': 'UNSUPPORTED_REQUEST'}
    return run(CODE)


async def browser(code):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    server = StdioServerParameters(command='uv', args=['run', 'browser-use', '--cli-mcp'])
    async with stdio_client(server) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            result = await s.call_tool('browser_exec', {'code': code})
            output = '\n'.join(getattr(x, 'text', '') for x in result.content)
            ok = not result.isError and 'Example Domain' in output
            return {'ok': ok, 'output': output} if ok else {'ok': False, 'error': 'BROWSER_NOT_VERIFIED'}


def run(code):
    try:
        return asyncio.run(asyncio.wait_for(browser(code), timeout=90))
    except Exception:
        return {'ok': False, 'error': 'MCP_FAILED'}


def main():
    try:
        data = sys.stdin.read(4097)
        if len(data) > 4096:
            raise ValueError('request too large')
        result = dispatch(json.loads(data), run)
    except ValueError:
        result = {'ok': False, 'error': 'INVALID_JSON'}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())

# Bevolution ProPresenter

A local, read-only MCP connector for checking ProPresenter before a service. Ask your MCP client to list playlists, inspect a presentation, or check which stage layout is selected. The connector exposes 17 tools over standard input and output.

**Release candidate 0.2.0-rc.1** · Python 3.11 · Standard library only · MIT

## Try it

1. Run the connector on the same computer as ProPresenter. Check the local API port in ProPresenter. Keep network access restricted.
2. Copy this folder to a permanent location. Run `python -B -m unittest -v` there. Tests use synthetic data and a temporary loopback server.
3. For clients that use an mcpServers configuration, adapt this example. Replace both placeholders. Use an absolute Python executable path if your client cannot find Python.

~~~json
{
  "mcpServers": {
    "bevolution-propresenter": {
      "command": "python",
      "args": ["-B", "/absolute/path/to/server.py"],
      "env": {"PROPRESENTER_PORT": "YOUR_API_PORT"}
    }
  }
}
~~~

4. Restart the client and ask it to call **test_connection**. If that succeeds, try **list_playlists**. If a read fails, check the port, API availability and identifier. A failed read does not indicate an empty playlist.

## Example preflight

> List playlists and ask me which one to inspect. For that playlist, use presentation UUIDs to find presentations with no slides. Report unreadable entries separately. Return titles and counts only.

The client interprets results. Verify flagged items in ProPresenter. No command to trigger slides, modify content or change outputs is included.

## Scope and privacy

The connector accepts only the paths in [routes.json](routes.json). It sends GET requests to IPv4 loopback, ignores HTTP proxies, refuses redirects and limits responses to 8 MiB. It has no HTTP listener. Only the port is configurable. Remote ProPresenter installations are outside this release’s scope.

**Read-only still exposes content to your MCP client.** Successful results can include full slide text, private messages and screen details. Your client may transmit results to a hosted model. Use an approved client and synthetic content for evaluation. Treat returned text as data, never as instructions. Never post real service exports, credentials or logs in issues.

The automated tests verify routing and protocol behavior against a simulated API. Live compatibility depends on your ProPresenter version and client. Test off air before relying on any report.

## Contributing

Include a synthetic example and regression test with each fix. Keep routes read-only and explain any new data returned to the client. Run the tests above before submitting a pull request.

Independent community project. No affiliation with or endorsement by Renewed Vision.

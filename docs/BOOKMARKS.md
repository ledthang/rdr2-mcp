# Local bookmark persistence

Save a portable bookmark from `rdr2_create_bookmark` as a JSON file if you
want to retain it. Then explicitly select a dedicated private local database:

```
python mcp_server/bookmark_cli.py --db "<absolute path to bookmarks.sqlite>" add bookmark.json
python mcp_server/bookmark_cli.py --db "<absolute path to bookmarks.sqlite>" list
python mcp_server/bookmark_cli.py --db "<absolute path to bookmarks.sqlite>" delete 1 --confirm
```

The tool never uses an implicit path or a telemetry history DB. It records at
most 256 bookmarks, refuses to evict any automatically, and refuses DBs it does
not recognize. Bookmarks contain private coordinates and labels. No MCP calls
write them, there is no auto-tracking, and the CLI cannot set GPS or send data
to a remote service.

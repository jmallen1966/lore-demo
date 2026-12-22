# The app on this VM

Five systemd units and a target that start the development stack from this checkout on boot: the MCP server, the
API, the assistant, the Slack process and the panel's Vite server, each reading the checkout's `.env` and writing to
`logs/<name>.log`. The stores are Docker containers with their own restart policy. Paths are this VM's.

| What | Command |
|---|---|
| Install or update the units and enable them at boot | `make vm-install` |
| Start, stop or restart everything | `sudo systemctl start\|stop\|restart lore-app.target` |
| One process | `sudo systemctl restart lore-app-slack` (or `-mcp`, `-api`, `-assistant`, `-ui`) |
| State of all five | `systemctl status 'lore-app-*' --no-pager` |

A Python change needs the process restarted; the panel's server picks up UI changes itself. The box in
`deploy/box` is the separate container stack and is not touched by this.

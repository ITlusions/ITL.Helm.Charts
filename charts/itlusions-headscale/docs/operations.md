# Headscale operations

Release `headscale` in namespace `itl-headscale`; the UI is release `headplane` in `itl-headscale-ui`. Server: `https://headscale.itlusions.com`.

## Connect a Linux client

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --login-server=https://headscale.itlusions.com --accept-routes --operator=$USER
tailscale configure systray --enable-startup=systemd   # optional tray icon (alpha); follow its output
```

Do not accept routes while on a LAN that the subnet router also advertises: the LAN traffic then goes into the tunnel. Turn the tunnel off there, or use `--accept-routes=false`.

## Verify the data path

A `tailscale ping` reply and an online peer only prove discovery.

```bash
tailscale ping --tsmp 100.64.0.2      # must answer: proves the WireGuard tunnel
ping 192.168.1.1                      # proves routing behind the gateway
```

Test routing from an outside network, not from a LAN that is itself advertised.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Discovery ping works, TSMP ping does not; gateway logs `wg: Received message with unknown type` | Headscale older than 0.29.8 reports wrong peer capability versions ([#3813](https://github.com/juanfont/headscale/issues/3813)). Upgrade Headscale. |
| TSMP works, hosts behind the gateway time out, `ip route get` shows the Wi-Fi address as `src` | `tailscale0` lost its IPv4 address. Run `sudo systemctl restart tailscaled`. |
| Headplane returns `403` over the VPN | VPN traffic reaches Traefik as the Cilium address of the gateway node. The allowlist has the ones for `itl-w01` and `itl-w03`; update it if a gateway runs elsewhere. |

## High availability

**Gateways.** `subnet-router` (preferably `itl-w01`, state in Secret `tailscale`) and `subnet-router-b` (preferably `itl-w03`, state in Secret `tailscale-b`) never share a node and advertise the same routes. Headscale makes one primary and moves the role when it stops answering. The role does not move back by itself. Approve the routes of a new gateway once:

```bash
kubectl -n itl-headscale exec deploy/headscale -- headscale nodes list-routes
kubectl -n itl-headscale exec deploy/headscale -- headscale nodes approve-routes -i <id> -r <routes>
```

Kubectl over the VPN goes through a gateway. Check that the other one is online with approved routes before you stop either.

**Headscale.** One instance only (SQLite): never raise `replicas`. Connected clients keep working while it is down, but nobody can join and gateway failover does not happen. It prefers a node without a gateway and leaves a failed node after 30 s.

**Node failure.** The Longhorn setting `node-down-pod-deletion-policy` is `do-nothing`, so the volume of a dead node may not be released and the new Headscale pod stays in `ContainerCreating`. Confirm the node is really off, then force delete the old pod:

```bash
kubectl -n itl-headscale delete pod <old-pod> --force --grace-period=0
```

**Backups.** None are scheduled. The Longhorn backup target is unavailable, so the only copies are the manual ones from the upgrade step below.

## Upgrade

1. Back up the database. Stop Headscale (`kubectl scale deploy/headscale --replicas=0`), copy the `headscale-data` volume from a temporary pod, and store it outside the repo: it holds the server's private key.
2. Change the image tags in `values.yaml`, bump the chart version, and compare `helm template` with `helm get manifest headscale`.
3. `helm upgrade headscale charts/itlusions-headscale -n itl-headscale --wait`
4. Verify the data path as above.

Keep the release names `headscale` and `headplane`.

## Internal names for VPN clients

`dnsExtraRecords` in `values.yaml` makes Headscale answer a name with an internal address, so VPN clients need no hosts file.

## Don't

- Patch chart-managed objects by hand. It causes apply conflicts on the next upgrade and the change is not recorded.

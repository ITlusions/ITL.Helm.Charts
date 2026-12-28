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
| Headplane returns `403` over the VPN | VPN traffic reaches Traefik as the Cilium address of the gateway node. The allowlist has the one for `itl-w01`; update it if the gateway moves. |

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

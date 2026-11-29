# Public HTTPS observations

The ChatGPT environment may not have network access to public Ventry URLs. Use the existing GitHub connector to inspect [Public HTTPS observation](https://github.com/lolokeksu09/Ventry/actions/workflows/public-https-observation.yml) run logs and its sanitized artifact. This is observation by an external GitHub-hosted runner, not direct browser access by ChatGPT or SSH access.

The fixed list covers site health and published revision, public license root denial, published engineering dashboard and aggregate public snapshot. The workflow runs daily, on changes to its own configuration/scripts, and by explicit dispatch. It does not publish or deploy anything. Manual dispatch from an authenticated terminal:

```sh
gh workflow run public-https-observation.yml --repo lolokeksu09/Ventry --ref main
```

All requests are GET, with normal HTTPS verification, no redirects, no secrets, no arbitrary URL parameter, bounded timeout and body. Only status, approved typed fields and collection time are retained. The result is public observation; it does not establish private Delivery state, installed APK, SSH access, entitlement or commercial acceptance. A site revision older than main can be expected after CI-only changes.

For interactive access, a separately tested and owner-authorized fixed-target public-read tool in the existing Ventry Engineering MCP gateway may reuse this contract. Do not expose a generic proxy, arbitrary URL fetching, private network, credentials or write operations. The active ECC tool-admission change must be accepted before modifying that gateway or its plugin manifest. A new tool is not available in ChatGPT until real deployment, catalog refresh and an actual call succeed.

# check-domain

    check-domain [options] <domain>

Checks that a domain is correctly delegated, served and signed. It isn't a resolver: it asks every
nameserver on every address, over UDP and TCP, and reports every disagreement and broken path, even
where a resolver would succeed by another route.

Nameservers are found by walking down from the root. The only recursive query it can make is the
optional `--root-resolver` lookup, which is used just to locate the root servers.

## Installing

It's tested on Python 3.12 and later. It installs on 3.11, the oldest version dnspython supports,
and will probably work there, but that's at your own risk.

Install it as a command with [pipx](https://pipx.pypa.io/) or [uv](https://docs.astral.sh/uv/):

    pipx install check-domain
    # or
    uv tool install check-domain

    check-domain example.com

`python -m check_domain` works too, wherever the package is installed.

## What it checks

* **Delegation:** the parent's NS set and glue against the zone's own data. If the parent's servers
  answer authoritatively for the domain, this can't be observed, and the output says so.
* **Each NS set separately:** when the parent's NS set and the zone's own NS set differ, a resolver
  that keeps the parent's set talks to different servers from one that replaces it with the zone's.
  Each set then gets its own summary: how many of its addresses answer, which SOA serial they serve
  and the DNSSEC result through those servers alone. It's a failure if one set can't reach the zone
  or gets a different DNSSEC result, and a warning if the sets serve different versions. Answers
  in later sections are labelled with the set their servers belong to.
* **Reachability:** every nameserver on every address, over UDP and TCP. The table's `LISTED BY`
  column says whether the parent, the zone or both list that nameserver. Addresses that aren't
  publicly routable, such as loopback, RFC 1918, link-local and documentation ranges, are reported
  as failures and not queried, because querying them would test the local network, not the zone.
* **Zone version:** the SOA serial on every server.
* **RRset consistency:** SOA, NS, DNSKEY, CDS, CDNSKEY, NSEC3PARAM, A, AAAA, MX, TXT, CAA and HTTPS
  at the apex, the addresses of in-domain nameservers, and anything added with `--check`.
* **Signing:** whether the zone is signed, with or without a DS, along with signature validity,
  algorithm rules and CDS/CDNSKEY. Every authoritative answer is searched for DNSKEY, RRSIG, NSEC and
  NSEC3 records, so the verdict says whether the zone was found unsigned (and how many answers were
  looked at), couldn't be checked because nothing answered, or carries signatures without a
  published DNSKEY. A signed zone with no DS gets the DS records it could publish.
* **Chain of trust:** every path from the root trust anchors to the zone's data, each listed with its
  status. Differing answers are grouped into variants, and each variant of the DS set is checked
  against each variant of the DNSKEY set, which catches faults that only appear when a resolver
  mixes answers from different servers, such as mid-rollover.

A BOGUS result is reported with its reason, and checking continues. A zone below a bogus one keeps
its own faults separate from the inherited one.

## Options

    --ds 'TEXT'         candidate DS record(s) to add to the zone's live DS set (repeatable)
    --ds-file FILE      file of candidate DS records to add (repeatable; '-' = stdin)
    --ds-replace 'TEXT' candidate DS record(s) to replace the zone's live DS set with (repeatable)
    --ds-replace-file FILE
                        file of candidate DS records to replace with (repeatable; '-' = stdin)
    --check NAME/TYPE   extra RRset to compare across servers (repeatable; e.g. www/A)
    --full-path         run the full checks on every zone from the root to the domain
    --ns-domains        run the full checks on the zones hosting the domain's nameservers
    --root-resolver IP  use this recursive resolver only to locate the root servers, e.g. 9.9.9.9
                        (default: built-in root hints)
    --trust-anchor F    override the built-in root trust anchors
    --allow-range CIDR  query nameserver addresses in this range even though it isn't publicly
                        routable (repeatable; 'all' allows every range). Such addresses are
                        then a NOTE rather than a FAIL
    -4 / -6             only test that address family
    --timeout N         per-attempt timeout in seconds (default 3)
    --retries N         UDP attempts before calling a server unreachable (default 2)
    --jobs N            servers probed in parallel (default 16)
    --max-paths N       paths to print per list (default 1000)
    --color WHEN        colour the report: auto (default), always or never
    -v                  show every result, even where all agree
    --version           print the version and exit

Exit code: 0 no issues, 1 warnings only, 2 failures, 3 usage or runtime error. NOTE and INFO lines
don't affect it, and neither do what-if verdicts.

While it runs, a status line on stderr shows the current step, queries so far and elapsed time. It
only appears when stderr is a terminal and is cleared before the report prints; add `2>/dev/null` to
hide it. The summary gives the total queries sent, including retries.

The report is coloured when stdout is a terminal, unless `NO_COLOR` is set or `TERM` is `dumb`. To keep
the colour when paging, use `--color always | less -R`.

## Testing a DS before publishing it

The DS flags describe the state you want. The tool shows what validators would see once it's
published, and nothing is actually published.

They take full DS records, bare `tag alg digtype digest` or BIND `dsset-` files. A record's owner
names the zone it's for, so one run can test DS records for several zones on the path. A bare
record, or the owner `@`, means the domain being checked. Owner names are absolute, with or without
the trailing dot.

* `--ds` and `--ds-file` add the record to the zone's live DS set, for example during a key rollover.
* `--ds-replace` and `--ds-replace-file` replace the zone's live DS set. If any record for a zone is
  a replace, that zone's new set is every record supplied for it.

Each record is first checked against the zone's live DNSKEY answers. Then the chain of trust is
worked out again from the root down, and every zone whose state would change is listed with a
verdict: `FIXES`, `BREAKS`, `NO CHANGE`, `PARTIAL` or `SECURE → INSECURE`. That includes zones you
supplied no DS for, such as a child whose stale DS starts to count once its parent becomes secure.
If a zone's own link would change but it's still held back by an insecure or bogus parent, the
verdict says so. A DS for a name that isn't one of the checked zones is reported and ignored, and
the what-if results never change the exit code.

For example, to test signed zones `second.top` and `third.second.top` before either has a DS:

    check-domain third.second.top \
        --ds-file dsset-second.top. --ds-file dsset-third.second.top.

## Scope

By default the domain gets the full checks, and its ancestors get only the chain of trust.

| Flags                       | Full checks                                         | Chain only                 |
|-----------------------------|-----------------------------------------------------|----------------------------|
| None                        | The domain                                          | Its ancestors              |
| `--full-path`               | The domain and every ancestor                       | None                       |
| `--ns-domains`              | The domain and its nameservers' zones, transitively | Ancestors of all of those  |
| `--full-path --ns-domains`  | Everything reachable through either relationship    | None                       |

Either flag adds a dependency tree and a list of every dependency path. In both, `[ns]` means the zone
hosts a nameserver of the zone to its left, and `[path]` means it's that zone's parent. Each path's
status is the worst zone after the first, with any problem hop marked, and a path stops where the next
zone would repeat. Each zone is only checked once, and cycles such as `com.` and `gtld-servers.net.`
are handled.

A nameserver name that doesn't exist isn't a dependency, so it adds no zones to the checks. It's
reported as a failure, and shown as a leaf in the tree.

The cost grows quickly. For example, on a typical connection in November 2026:

| Command                                     | Zones fully checked | Queries | Time  |
|---------------------------------------------|---------------------|---------|-------|
| `cloudflare.com`                            | 1                   | 1,240   | 3s    |
| `--full-path cloudflare.com`                | 3                   | 3,930   | 28s   |
| `--ns-domains amazon.com`                   | 5                   | 2,911   | 13s   |
| `--full-path --ns-domains amazon.com`       | 24                  | 13,143  | 1m47s |

## Known limits

* Results come from one vantage point. Other anycast instances of the same address may behave
  differently.
* Data that changes during the run shows as an inconsistency. DNS is loosely coherent, so differing
  SOA serials are a WARN, not a FAIL. Busy zones such as `com.` often show this, so re-run to see
  whether a difference settles.
* Consistency checks cover the RRsets listed above, not the whole zone.
* The larger scopes send many queries, including to the root and TLD servers. Rate limiting could
  look like an unreachable server, so re-check a timeout on its own before believing it.

## Tests

The tests run offline against in-memory signed zones:

    python3 -m venv .venv
    .venv/bin/pip install -e '.[test]'
    .venv/bin/pytest

## Bug reporting

Please use the issues feature, or, of course, offer to contribute.

## Licence

Copyright 2024-2026 Karl Dyson. Licensed under the [Apache License, Version 2.0](LICENSE).

There's no warranty that this code is safe, secure, or fit for any purpose. Read it and check its
suitability for your use case before relying on it.

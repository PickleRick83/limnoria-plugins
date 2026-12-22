# Test and deployment checklist

## Local
Run `python -m unittest discover -s NetworkEnforcer/tests -v` from the repository root. The test
harness provides minimal simulated Limnoria APIs, not real networking. It
checks policy, database persistence, notice matching, delegated roles and
AutoOper safety gates. Run `python -m compileall -q AutoOper NetworkEnforcer`.
No real IRC commands or remote network actions are sent by these tests.

## Live acceptance (staging/disposable clients)
1. Confirm correct plugin versions, SASL/TLS and numeric 381 after restart.
2. Verify the owner and a non-owner test account; an unauthenticated nick and
   commands on other configured networks must fail closed.
3. Grant observer to a disposable authenticated account; verify read-only access
   and denial of KILL. Grant operator, test confirmation and revocation.
4. Use a disposable connection with distinct identity. Whitelist it, verify
   a KILL request is denied, remove protection and test KILL on that disposable
   client only. Verify matching received-KILL and client-exit notices.
5. Query AKILL LIST without issuing a ban. Match exact service host and notices.
   Test KLINE/AKILL only in an isolated staging environment; never ban shared
   production IP space as a test.
6. Test configured literal spam and observed cross-channel patterns; monitor
   mode must record, not punish. Emergency stop must persist after restart;
   resume must return to monitor.
7. Before enabling automatic KILL, require explicit review of abuse cases and
   validate all enabled channel/response settings, owner and whitelist entries,
   notice evidence and rate limits.

No live network tests were performed against this consolidated build in the
packaging environment. Earlier plugin versions were deployed separately; the
public configuration adaptation needs its own acceptance test.

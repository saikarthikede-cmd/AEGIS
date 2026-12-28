# AEGIS v1.2 clean-PC test

Needs: a Windows PC or a new Windows user without Python or Node, the installer, and a throwaway free API key from one supported provider. Delete the key at the provider after the test. Never paste the key into chat, a file or a screenshot. Windows may warn that the installer is unsigned; that is expected for now.

1. Check the installer's SHA-256 against `release/SHA256SUMS.txt`, then install.
2. Open the app. Settings shows the version and commit of this build (`1.2.0`). Sending shows as OFF.
3. Open **Ask** (the first item in the navigation). It shows six steps on one page: add a document, ask, where may this go, review, approve, answer.
4. **Add a document.** Drag or pick `demo/synthetic_vendor_review.txt`. Parsing and indexing start automatically; wait for the "parsed and indexed" message. Plain errors are shown if a file cannot be read.
5. **Ask.** Type a question (for example "Which findings are rated High and what remediation is recommended?") and pick a reviewer.
6. **Where may this go.** It defaults to "Stay on this computer". Choose "Allow AI review of this content"; a confirmation explains that the workspace becomes Controlled external / Internal. Confirm it.
7. **Review.** Build the masked preview. Check that:
   - every `[REDACTED:…]` and `[[AEGIS:TOKEN:…]]` is highlighted with a category label such as "Person 2", and no raw value is shown;
   - the exact-bytes view is collapsed by default and its SHA-256 matches the hash shown above it.
8. **Hide one more item.** Select an ordinary word or phrase in the readable message and click "Also hide this". It is masked. Now select a phrase that is *not* in the message and click "Also hide this": the app says the text was not found, instead of doing nothing.
9. **Unmask one non-secret item.** Tick "Show it for this send" on a Person or Email item; the preview is rebuilt and that item now shows its real value for this send only. Secrets have no such control and read "Secrets can never be shown".
10. **Name detection offline.** Before sending, disconnect from the internet. Step 4-9 still work: names such as the ones in the demo file are detected locally with no network. (If the model were missing, preview would be refused with a plain message instead of skipping names.)
11. **Approve.** Approve in the native Windows box. The approval binds these exact bytes.
12. **Send.** Turn sending on in Settings first if it is off (native confirmation). Enter the throwaway key on screen. Send the approved request.
13. **Answer.** Read the answer. Real values are restored **on this computer only** (a banner says so, with a switch to the masked version). Follow the "Open the audit entry" link to the Audit Center.
14. **Refusals.** Make a workspace Local only (or Protected) and try to preview from Ask: it is refused with a plain reason and a next step.
15. Try to send the same approval again. Expect a refusal (single use).
16. Turn sending off. Try to send. Expect a refusal.
17. Audit screen: the events are there and the chain verifies. Confirm no raw secret, key, company term, restored answer or document text appears in the audit events.
18. Disconnect from the internet. Rebuild the index and search again. It works.
19. Uninstall. Check what stays behind matches the documentation.
20. Delete the throwaway key at the provider.

Report for each step: pass or fail, and a screenshot only of a failure (hide anything sensitive).

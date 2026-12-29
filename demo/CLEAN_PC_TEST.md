# AEGIS v1.2 clean-PC test

## What to copy to the test PC

Copy these four files into one folder on the Windows PC:

1. `AEGIS_1.2.0_x64-setup.exe` (the installer)
2. `SHA256SUMS.txt`
3. `CLEAN_PC_TEST.md` (this checklist)
4. `synthetic_vendor_review.txt` (the made-up demo document from the `demo` folder)

Use a Windows PC or a new Windows user without Python or Node. A throwaway free API key from a supported provider is needed only for the send step; delete it at the provider after the test. Never paste the key into chat, a file or a screenshot. Windows may warn that the installer is unsigned; that is expected for this pilot.

## Test steps

1. Open PowerShell in the folder containing the installer and checksum file. Run:

   ```powershell
   Get-FileHash .\AEGIS_1.2.0_x64-setup.exe -Algorithm SHA256
   Get-Content .\SHA256SUMS.txt
   ```

   **Expect:** the `Hash` value from the first command exactly matches the 64-character hash on the second command's line for `AEGIS_1.2.0_x64-setup.exe`. If it does not match, stop; do not install.

2. Double-click `AEGIS_1.2.0_x64-setup.exe` and complete the installer. If Windows asks whether to run the unsigned app, choose the option to continue only if you trust this test copy.

3. Open AEGIS. Open **Settings**. **Expect:** the app reports version `1.2.0`; **Sending is off**.

4. Open **Ask** (the first item in the left navigation). **Expect:** one page shows six numbered sections: Add a document, Ask, Where may this go?, Review, Approve/Send, and Answer.

5. **Add a document.** Drag `synthetic_vendor_review.txt` into the drop area, or click the file picker and select it. **Expect:** AEGIS reports that it parsed and indexed the file. If an error appears, record its plain-language message.

6. **Ask a question.** In the Question box, enter: `Which findings are rated High and what remediation is recommended?` Leave the suggested reviewer selected. **Expect:** your question remains visible in the box.

7. **Where may this go?** **Expect:** the default choice is **Stay on this computer**. Select **Allow AI review of this content**. A confirmation box explains that the workspace becomes Controlled external / Internal and still requires your approval. Read it, then click **Allow AI review**.

8. **Build the preview.** Click **Build masked preview**. **Expect:** the preview shows readable system and user messages; each redaction or token is highlighted with a category label (for example, Person 1), but the original values are not printed in the labels. The **Exact bytes** section starts collapsed; its hash is shown above.

9. **Hide two items, then unmask a different one.** In the masked user message, select a phrase that appears in the message and click **Also hide this**. Select a second, different phrase in the newly rebuilt message and click **Also hide this** again. **Expect:** both selected phrases remain masked after the second action. Now tick **Show it for this send** on a different reversible item, such as an Email item. **Expect:** the preview rebuilds; the two hidden phrases remain masked, and only the selected non-secret item is shown for this send. Secret items say **Secrets can never be shown** and have no unmask checkbox.

10. **Try a selection that isn't in the message.** Select text that is not present in the question or source message and click **Also hide this**. **Expect:** the app says it could not find the selected text and that nothing was hidden. The latest preview remains on screen.

11. **Check offline name detection.** Disconnect this PC from the internet. Rebuild the preview if necessary. **Expect:** name detection still works locally and the preview is not blocked by a network wait. If name detection's model or data files were missing, AEGIS would refuse scanning/preview with a plain message instead of skipping detection.

12. **Reconnect to the internet before sending.** This is required to contact the chosen provider. If the connection cannot be restored, do not attempt the send; mark this step not run.

13. **Approve and send.** In Settings, choose the provider and enter a throwaway API key on screen. Turn sending on; read the native Windows confirmation and confirm. Return to Ask, review the exact payload again, click **Approve this exact payload**, and confirm in the native Windows box. Then click **Send approved request**. **Expect:** AEGIS shows sending progress and then an answer. No request is sent before approval.

14. **Check the answer.** **Expect:** a banner says real values were restored on this computer only; a switch shows the masked version. Click **Open the audit entry**. Confirm the audit chain verifies and no raw secret, key, company word, restored answer or document text appears in the audit events.

15. **Check Local-only and Protected refusal.** In Workspaces, make a workspace Local only, then try previewing from Ask. **Expect:** a plain refusal and next step. Repeat with a Protected workspace; Protected content must be refused regardless of mode.

16. **Check single-use approval and sending off.** Try to send the same approval a second time; **expect refusal**. Turn sending off in Settings and try to send; **expect refusal**.

17. **Check local search offline.** Disconnect from the internet again. Rebuild the index and search. **Expect:** it works without downloading model files during runtime. Reconnect when done.

18. **Uninstall.** Use Windows Settings → Apps (or the app's uninstaller). **Expect:** uninstall completes. Check that remaining data matches the documented retention behavior.

19. **Delete the throwaway key** from the provider's account controls.

## Report

For each numbered step, record **pass**, **fail**, or **not run**, plus a short note. Attach a screenshot only for a failure, and hide anything sensitive. This checklist is not considered passed until a person runs it on a separate clean Windows PC/new user and records the result.

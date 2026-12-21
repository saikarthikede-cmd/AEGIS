# AEGIS v1.1 clean-PC test

Needs: a Windows PC or a new Windows user without Python or Node, the installer, and a throwaway free API key from one supported provider. Delete the key at the provider after the test. Never paste the key into chat, a file or a screenshot. Windows may warn that the installer is unsigned; that is expected for now.

1. Check the installer's SHA-256 against `SHA256SUMS.txt`, then install.
2. Open the app. Settings shows the version and commit of this build. Sending shows as OFF.
3. Create a workspace that is Local only and Protected. Upload `demo/synthetic_vendor_review.txt`. Wait for parse and index. Ask a question and try to preview. Expect a refusal with a plain reason.
4. Edit the workspace to allow external review (Internal) and confirm. Preview again. The payload shows masks and no raw password, email or IP. Approve is explained as blocked because sending is off.
5. Settings: turn sending on. The native box appears. Confirm. The "Sending is on" indicator shows on every screen.
6. Settings: pick the provider and paste the throwaway key on screen.
7. Ask a question, review the payload, approve in the native box, send, read the answer.
8. Try to send the same approval again. Expect a refusal.
9. Turn sending off. Try to send. Expect a refusal.
10. Audit screen: the events are there and the chain verifies.
11. Disconnect from the internet. Build the index and search again. It works.
12. Uninstall. Check what stays behind matches the documentation.
13. Delete the throwaway key at the provider.

Report for each step: pass or fail, and a screenshot only of a failure (hide anything sensitive).

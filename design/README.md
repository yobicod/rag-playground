# Policy Library review

[Open the gallery](http://localhost:3001/) or run the following from the repository root.

    python3 -m http.server 3001 --bind 127.0.0.1 --directory design/prototypes

No build or installation. Open [review.html](review.html) locally to compare the saved screenshots. See [inventory](PAGE_INVENTORY.md), [system](DESIGN_SYSTEM.md) and [review findings](FINAL_REVIEW.md).

## Product and navigation

Insurance staff working with a synthetic corpus need to find benefits across mixed formats, check each answer and control who can see changing policies. The proposed workspace starts with documents. Ask is a peer destination. The reader opens from either a result or a file. Upload and access are contextual sheets. Administrators get two additional destinations. Ownership controls edits regardless of role.

## Review sequence

1. Select Sign in and choose Alice to populate the demo fields. Choose Upload and use the sample policy. Acknowledge processing. Wait about seven seconds.
2. Open the resulting row and choose Ask this document. Select the outpatient question and follow the citation to the highlighted amount. Try the Claims process image separately.
3. Grant Claims team access. In another tab open the gallery and sign in as Bob. Check Shared with me. Revoke as Alice and revisit as Bob. Try the same flow with a direct grant. Multiple grants are additive.
4. Delete the test file. Inspect Activity as Maya. Try Kai for a separate tenant. Expand Dialogs and alternate states in the gallery to reproduce failures.
5. Reset demo in the gallery restores the seed records. Roles live in session storage per tab. Documents, membership and events persist in local storage for this origin. Gallery links can deliberately switch identities. Only use synthetic filenames. The frontend contains the entire demo dataset.

The gallery preview uses a fixed seed for repeatability. A processing fixture stays in that state for review. New sample uploads and retries advance automatically.

# Accepted proposals can contain decline reasons

An accepted proposal should remain accepted and only allow a match rating as follow-up. In the original version, a mentor could open **Decline** after accepting the same proposal and submit a decline reason. Ops would then see both the acceptance and the decline reason on one record.

## Reproduce on the original version

From the repository root, create a separate checkout of `0c42010` to run the original code with its own demo database.

```bash
git worktree add --detach ../matching-before-fix 0c42010
```

If the fixed app is already running on ports `8000` and `5173`, stop its dev servers first. In one terminal, start Django from the original checkout.

```bash
cd ../matching-before-fix/backend
uv sync --locked
uv run python manage.py migrate
uv run python manage.py seed_proposal
uv run python manage.py runserver
```

In a second terminal, start Vite from the `frontend` directory of the original checkout.

```bash
npm ci
npm run dev
```

1. Open the [Dev inbox](http://localhost:5173/), click **Accept**, and wait for the confirmation. Return to the inbox without submitting a rating.
2. Open **Decline** from the **same email**, select **Student did not seem like a good fit for me**, and click **Submit**.
3. Open [Proposals](http://localhost:5173/proposals). The saved response contains both `"value": "accept"` and `"reason": {"no_good_fit": true}`.

## Root cause

The backend rejected the second decision with `400 Response already recorded`, so `accept` remained saved. The frontend treated that response as a signal to show the follow-up form, but chose the form based on the **Decline** URL instead of the stored decision. When the form sent a `PATCH`, the backend checked whether a reason already existed but did not check whether the saved decision was `reject`.

With the fix applied, the opposite link shows the existing acceptance and hides the decline form. The API also rejects a decline reason for an accepted proposal and leaves its saved response unchanged.

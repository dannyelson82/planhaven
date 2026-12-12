"""The authorization matrix (SECURITY.md §7.4): every route, and who may call it.

Classes:
- public        no sign-in needed (health, setup status)
- public_origin no sign-in, but unsafe requests must come from our Origin
- partial       any session, including password-only (second-factor and sign-out flows)
- enroll        partial only while the account has no second factor; otherwise step-up
- verified      a session that completed the second factor
- step_up       verified, with a second factor in the last 5 minutes
- admin         admin with step-up; everyone else gets 404
- share         a share-link guest (ADR 0015): only their link session counts; accounts get 401
- sync          a sync key only (accounts get 401)
- mcp           an AI app's access token only (ADR 0019; accounts get 401)
- upload        an AI app's one-time upload link token only (accounts get 401)
- app_only      the iPhone app's access token only (ADR 0021; browser sessions get 403)

The iPhone app's token (ADR 0021) is a column of its own: see `app_expect`. It works wherever a
verified session does, except the routes in APP_WEB_ONLY (account security, AI connections,
keys, share links), and never on partial, enroll, step-up or admin routes.

The OAuth endpoints AI apps call from their own servers (register, token, revoke) are
"public": they read no cookies, so cross-origin calls carry no ambient authority.

A route missing from this table fails the tests. When token principals (sync, PAT, OAuth)
arrive, they get their own columns.
"""

MATRIX: dict[tuple[str, str], str] = {
    ("GET", "/healthz"): "public",
    ("GET", "/readyz"): "public",
    ("GET", "/api/v1/setup"): "public",
    ("GET", "/static/{file_path:path}"): "public",
    ("GET", "/sw.js"): "public",
    # The calendar feed: its key is in the URL (no session); unknown keys get 404.
    ("GET", "/ics/{key}.ics"): "public",
    # Reminders sync: a sync key only (accounts get 401).
    ("GET", "/api/v1/sync/pull"): "sync",
    ("POST", "/api/v1/sync/push"): "sync",
    # A file sent to an AI app's one-time upload link: its token only (accounts get 401).
    ("PUT", "/api/v1/ai/upload"): "upload",
    # AI apps (ADR 0019): discovery and OAuth are public (no cookies are read); /mcp takes
    # an access token only.
    ("GET", "/.well-known/oauth-authorization-server"): "public",
    ("GET", "/.well-known/oauth-protected-resource"): "public",
    ("GET", "/.well-known/oauth-protected-resource/mcp"): "public",
    ("POST", "/oauth/register"): "public",
    ("GET", "/oauth/authorize"): "public",
    ("POST", "/oauth/token"): "public",
    ("POST", "/oauth/revoke"): "public",
    ("POST", "/mcp"): "mcp",
    ("GET", "/mcp"): "public",
    ("DELETE", "/mcp"): "public",
    ("GET", "/api/v1/oauth/requests/{request_id}"): "verified",
    ("POST", "/api/v1/oauth/requests/{request_id}/approve"): "step_up",
    ("POST", "/api/v1/oauth/requests/{request_id}/deny"): "verified",
    # The change feed for offline copies (ADR 0021): the person's own view.
    # Each person's project folders (ADR 0022).
    ("GET", "/api/v1/folders"): "verified",
    ("POST", "/api/v1/folders"): "verified",
    ("PATCH", "/api/v1/folders/{folder_id}"): "verified",
    ("DELETE", "/api/v1/folders/{folder_id}"): "verified",
    ("PUT", "/api/v1/projects/{project_id}/folder"): "verified",
    ("GET", "/api/v1/changes"): "verified",
    ("GET", "/api/v1/changes/snapshot"): "verified",
    ("GET", "/api/v1/account/apps"): "verified",
    ("DELETE", "/api/v1/account/apps/{grant_id}"): "verified",
    ("POST", "/api/v1/live/ticket"): "app_only",
    ("GET", "/api/v1/ai/connections"): "verified",
    # Widening a connection needs step-up; that is checked in the service (tests/db/test_ai).
    ("PATCH", "/api/v1/ai/connections/{grant_id}"): "verified",
    ("DELETE", "/api/v1/ai/connections/{grant_id}"): "verified",
    # Turning the "No rate limit" switch on needs step-up, checked in the service
    # (tests/db/test_ai_rate_limit).
    ("PUT", "/api/v1/ai/connections/{grant_id}/rate-limit"): "verified",
    ("GET", "/api/v1/ai/suggestions"): "verified",
    ("POST", "/api/v1/ai/suggestions/{suggestion_id}/approve"): "verified",
    ("POST", "/api/v1/ai/suggestions/{suggestion_id}/decline"): "verified",
    ("POST", "/api/v1/ai/suggestions/approve-all"): "verified",
    ("GET", "/api/v1/ai/changes"): "verified",
    ("POST", "/api/v1/ai/changes/{change_id}/undo"): "verified",
    ("GET", "/push-sw.js"): "public",
    ("GET", "/manifest.webmanifest"): "public",
    ("GET", "/icons/{file_path:path}"): "public",
    ("GET", "/{path:path}"): "public",
    ("POST", "/api/v1/setup"): "public_origin",
    ("POST", "/api/v1/auth/login"): "public_origin",
    ("POST", "/api/v1/auth/passkeys/login/options"): "public_origin",
    ("POST", "/api/v1/auth/passkeys/login"): "public_origin",
    ("POST", "/api/v1/invites/check"): "public_origin",
    ("POST", "/api/v1/invites/accept"): "public_origin",
    ("POST", "/api/v1/password-reset/check"): "public_origin",
    ("POST", "/api/v1/password-reset"): "public_origin",
    ("GET", "/api/v1/auth/session"): "partial",
    ("GET", "/api/v1/auth/mfa/status"): "partial",
    ("POST", "/api/v1/auth/mfa/totp/confirm"): "partial",
    ("POST", "/api/v1/auth/mfa/totp/verify"): "partial",
    ("POST", "/api/v1/auth/mfa/recovery/verify"): "partial",
    ("POST", "/api/v1/auth/passkeys/verify/options"): "partial",
    ("POST", "/api/v1/auth/passkeys/verify"): "partial",
    # Registration re-checks the enroll rule after verifying the credential.
    ("POST", "/api/v1/auth/passkeys/register"): "partial",
    ("POST", "/api/v1/auth/logout"): "partial",
    ("POST", "/api/v1/auth/mfa/totp/enroll"): "enroll",
    ("POST", "/api/v1/auth/passkeys/register/options"): "enroll",
    ("GET", "/api/v1/auth/sessions"): "verified",
    ("DELETE", "/api/v1/auth/sessions/{session_id}"): "verified",
    ("POST", "/api/v1/auth/sessions/revoke-others"): "verified",
    ("GET", "/api/v1/auth/passkeys"): "verified",
    ("GET", "/api/v1/notifications"): "verified",
    ("GET", "/api/v1/about"): "verified",
    ("POST", "/api/v1/notifications/{notification_id}/read"): "verified",
    ("GET", "/api/v1/notifications/unread"): "verified",
    ("POST", "/api/v1/notifications/read-all"): "verified",
    ("GET", "/api/v1/notification-settings"): "verified",
    ("PUT", "/api/v1/notification-settings"): "verified",
    ("GET", "/api/v1/push/key"): "verified",
    ("GET", "/api/v1/push/devices"): "verified",
    ("POST", "/api/v1/push/devices"): "verified",
    ("DELETE", "/api/v1/push/devices/{device_id}"): "verified",
    ("POST", "/api/v1/push/forget"): "verified",
    ("POST", "/api/v1/push/test"): "verified",
    ("GET", "/api/v1/people/status"): "verified",
    ("GET", "/api/v1/onboarding"): "verified",
    ("PUT", "/api/v1/tasks/{task_id}/chore"): "verified",
    ("GET", "/api/v1/keys"): "verified",
    ("POST", "/api/v1/keys"): "step_up",
    ("DELETE", "/api/v1/keys/{key_id}"): "verified",
    ("PUT", "/api/v1/keys/feed-details"): "verified",
    ("GET", "/api/v1/sync/lists"): "verified",
    ("PUT", "/api/v1/lists/{list_id}/sync"): "verified",
    ("GET", "/api/v1/list-items/{item_id}/list"): "verified",
    ("GET", "/api/v1/chores"): "verified",
    ("GET", "/api/v1/chores/to-review"): "verified",
    ("POST", "/api/v1/tasks/{task_id}/submissions"): "verified",
    ("GET", "/api/v1/tasks/{task_id}/submissions"): "verified",
    ("PUT", "/api/v1/submissions/{submission_id}/photo"): "verified",
    ("POST", "/api/v1/submissions/{submission_id}/review"): "verified",
    ("GET", "/api/v1/submissions/{submission_id}/photo"): "verified",
    ("GET", "/api/v1/submissions/{submission_id}/photo/thumbnail"): "verified",
    ("PUT", "/api/v1/onboarding"): "verified",
    ("GET", "/api/v1/presence"): "verified",
    ("PUT", "/api/v1/presence"): "verified",
    ("GET", "/api/v1/conversations"): "verified",
    ("POST", "/api/v1/conversations"): "verified",
    ("GET", "/api/v1/conversations/{conversation_id}"): "verified",
    ("PATCH", "/api/v1/conversations/{conversation_id}"): "verified",
    ("GET", "/api/v1/conversations/{conversation_id}/messages"): "verified",
    ("POST", "/api/v1/conversations/{conversation_id}/messages"): "verified",
    ("POST", "/api/v1/conversations/{conversation_id}/read"): "verified",
    ("POST", "/api/v1/conversations/{conversation_id}/leave"): "verified",
    ("POST", "/api/v1/conversations/{conversation_id}/members"): "verified",
    ("DELETE", "/api/v1/messages/{message_id}"): "verified",
    # Projects and tasks: verified, then the caller's project role (tests/db/test_projects.py)
    ("GET", "/api/v1/projects"): "verified",
    ("POST", "/api/v1/projects"): "verified",
    ("GET", "/api/v1/projects/{project_id}"): "verified",
    ("PATCH", "/api/v1/projects/{project_id}"): "verified",
    ("DELETE", "/api/v1/projects/{project_id}"): "verified",
    ("GET", "/api/v1/projects/{project_id}/tasks"): "verified",
    ("POST", "/api/v1/projects/{project_id}/tasks"): "verified",
    ("PATCH", "/api/v1/tasks/{task_id}"): "verified",
    ("DELETE", "/api/v1/tasks/{task_id}"): "verified",
    # Sharing: verified; project role and step-up checked inside (tests/db/test_sharing.py)
    ("GET", "/api/v1/people"): "verified",
    ("GET", "/api/v1/projects/{project_id}/members"): "verified",
    ("POST", "/api/v1/projects/{project_id}/members"): "verified",
    ("PATCH", "/api/v1/projects/{project_id}/members/{user_id}"): "verified",
    ("DELETE", "/api/v1/projects/{project_id}/members/{user_id}"): "verified",
    # Lists: verified, then project role (tests/db/test_lists.py)
    ("GET", "/api/v1/projects/{project_id}/lists"): "verified",
    ("POST", "/api/v1/projects/{project_id}/lists"): "verified",
    ("GET", "/api/v1/lists/{list_id}"): "verified",
    ("PATCH", "/api/v1/lists/{list_id}"): "verified",
    ("DELETE", "/api/v1/lists/{list_id}"): "verified",
    ("POST", "/api/v1/lists/{list_id}/items"): "verified",
    ("POST", "/api/v1/lists/{list_id}/items/bulk"): "verified",
    ("POST", "/api/v1/notes/{note_id}/archive"): "verified",
    ("GET", "/api/v1/assets/{asset_id}/service"): "verified",
    ("PUT", "/api/v1/assets/{asset_id}/distance-unit"): "verified",
    ("POST", "/api/v1/assets/{asset_id}/readings"): "verified",
    ("DELETE", "/api/v1/asset-readings/{reading_id}"): "verified",
    ("POST", "/api/v1/assets/{asset_id}/service-schedules"): "verified",
    ("PUT", "/api/v1/service-schedules/{schedule_id}"): "verified",
    ("DELETE", "/api/v1/service-schedules/{schedule_id}"): "verified",
    ("POST", "/api/v1/assets/{asset_id}/service-records"): "verified",
    ("DELETE", "/api/v1/service-records/{record_id}"): "verified",
    ("POST", "/api/v1/lists/{list_id}/move-items"): "verified",
    ("PATCH", "/api/v1/list-items/{item_id}"): "verified",
    ("DELETE", "/api/v1/list-items/{item_id}"): "verified",
    # Notes: verified, then project role (tests/db/test_notes.py)
    ("GET", "/api/v1/projects/{project_id}/notes"): "verified",
    ("POST", "/api/v1/projects/{project_id}/notes"): "verified",
    ("GET", "/api/v1/notes/{note_id}"): "verified",
    ("PUT", "/api/v1/notes/{note_id}"): "verified",
    ("DELETE", "/api/v1/notes/{note_id}"): "verified",
    ("GET", "/api/v1/projects/{project_id}/note-cards"): "verified",
    ("GET", "/api/v1/projects/{project_id}/layout"): "verified",
    ("PUT", "/api/v1/projects/{project_id}/layout"): "verified",
    ("DELETE", "/api/v1/projects/{project_id}/layout"): "verified",
    ("POST", "/api/v1/notes/{note_id}/checklist"): "verified",
    # Attachments: verified, then project role (tests/db/test_attachments.py)
    ("GET", "/api/v1/projects/{project_id}/attachments"): "verified",
    ("POST", "/api/v1/projects/{project_id}/attachments"): "verified",
    ("GET", "/api/v1/attachments/{attachment_id}"): "verified",
    ("GET", "/api/v1/attachments/{attachment_id}/download"): "verified",
    ("GET", "/api/v1/attachments/{attachment_id}/view"): "verified",
    ("GET", "/api/v1/attachments/{attachment_id}/thumbnail"): "verified",
    ("DELETE", "/api/v1/attachments/{attachment_id}"): "verified",
    # Assets: verified, then asset role; sharing needs step-up inside (tests/db/test_assets.py)
    ("GET", "/api/v1/assets"): "verified",
    ("POST", "/api/v1/assets"): "verified",
    ("GET", "/api/v1/assets/{asset_id}"): "verified",
    ("PUT", "/api/v1/assets/{asset_id}"): "verified",
    ("DELETE", "/api/v1/assets/{asset_id}"): "verified",
    ("PUT", "/api/v1/projects/{project_id}/asset"): "verified",
    ("PUT", "/api/v1/assets/{asset_id}/photo"): "verified",
    ("DELETE", "/api/v1/assets/{asset_id}/photo"): "verified",
    ("GET", "/api/v1/assets/{asset_id}/photo"): "verified",
    ("GET", "/api/v1/assets/{asset_id}/photo/thumbnail"): "verified",
    ("POST", "/api/v1/contacts/import"): "verified",
    ("GET", "/api/v1/list-item-suggestions"): "verified",
    ("GET", "/api/v1/templates"): "verified",
    ("GET", "/api/v1/projects/{project_id}/share-links"): "verified",
    ("POST", "/api/v1/projects/{project_id}/share-links"): "verified",
    ("POST", "/api/v1/share-links/{link_id}/revoke"): "verified",
    ("GET", "/api/v1/share-links/{link_id}/events"): "verified",
    ("POST", "/api/v1/share/open"): "public_origin",
    ("POST", "/api/v1/share/leave"): "public_origin",
    ("GET", "/api/v1/share/view"): "share",
    ("POST", "/api/v1/share/tasks/{task_id}"): "share",
    ("POST", "/api/v1/share/list-items/{item_id}"): "share",
    ("POST", "/api/v1/share/notes/{note_id}/add"): "share",
    ("POST", "/api/v1/share/files"): "share",
    ("GET", "/api/v1/share/files/{attachment_id}/{part}"): "share",
    ("GET", "/api/v1/experiments"): "verified",
    ("PUT", "/api/v1/experiments/{name}"): "verified",
    ("GET", "/api/v1/admin/experiments"): "admin",
    ("PUT", "/api/v1/admin/experiments"): "admin",
    ("GET", "/api/v1/templates/{template_id}"): "verified",
    ("POST", "/api/v1/lists/{list_id}/template"): "verified",
    ("POST", "/api/v1/projects/{project_id}/tasks/template"): "verified",
    ("POST", "/api/v1/templates/{template_id}/use"): "verified",
    ("PATCH", "/api/v1/templates/{template_id}"): "verified",
    ("DELETE", "/api/v1/templates/{template_id}"): "verified",
    ("DELETE", "/api/v1/template-items/{item_id}"): "verified",
    ("GET", "/api/v1/templates/{template_id}/members"): "verified",
    ("POST", "/api/v1/templates/{template_id}/members"): "verified",
    ("PATCH", "/api/v1/templates/{template_id}/members/{user_id}"): "verified",
    ("DELETE", "/api/v1/templates/{template_id}/members/{user_id}"): "verified",
    ("GET", "/api/v1/contacts/{contact_id}/vcard"): "verified",
    ("PUT", "/api/v1/contacts/{contact_id}/photo"): "verified",
    ("DELETE", "/api/v1/contacts/{contact_id}/photo"): "verified",
    ("GET", "/api/v1/contacts/{contact_id}/photo"): "verified",
    ("GET", "/api/v1/contacts/{contact_id}/photo/thumbnail"): "verified",
    ("GET", "/api/v1/assets/{asset_id}/members"): "verified",
    ("POST", "/api/v1/assets/{asset_id}/members"): "verified",
    ("PATCH", "/api/v1/assets/{asset_id}/members/{user_id}"): "verified",
    ("DELETE", "/api/v1/assets/{asset_id}/members/{user_id}"): "verified",
    # Contacts, quotes, costs: verified, then contact or project role (tests/db/test_contacts.py)
    ("GET", "/api/v1/contacts"): "verified",
    ("POST", "/api/v1/contacts"): "verified",
    ("GET", "/api/v1/contacts/{contact_id}"): "verified",
    ("PUT", "/api/v1/contacts/{contact_id}"): "verified",
    ("DELETE", "/api/v1/contacts/{contact_id}"): "verified",
    ("GET", "/api/v1/contacts/{contact_id}/members"): "verified",
    ("POST", "/api/v1/contacts/{contact_id}/members"): "verified",
    ("PATCH", "/api/v1/contacts/{contact_id}/members/{user_id}"): "verified",
    ("DELETE", "/api/v1/contacts/{contact_id}/members/{user_id}"): "verified",
    ("GET", "/api/v1/projects/{project_id}/quotes"): "verified",
    ("POST", "/api/v1/projects/{project_id}/quotes"): "verified",
    ("PATCH", "/api/v1/quotes/{quote_id}"): "verified",
    ("DELETE", "/api/v1/quotes/{quote_id}"): "verified",
    ("GET", "/api/v1/projects/{project_id}/costs"): "verified",
    ("POST", "/api/v1/projects/{project_id}/costs"): "verified",
    ("DELETE", "/api/v1/costs/{cost_id}"): "verified",
    ("GET", "/api/v1/costs/{cost_id}"): "verified",
    ("PATCH", "/api/v1/costs/{cost_id}"): "verified",
    ("POST", "/api/v1/costs/{cost_id}/items"): "verified",
    ("PATCH", "/api/v1/cost-items/{item_id}"): "verified",
    ("DELETE", "/api/v1/cost-items/{item_id}"): "verified",
    # Task needs (items from the project's lists): verified, then project role
    ("GET", "/api/v1/projects/{project_id}/task-needs"): "verified",
    ("PUT", "/api/v1/tasks/{task_id}/needs"): "verified",
    # Trash: verified, then the item's own role rules (tests/db/test_trash.py)
    ("GET", "/api/v1/trash"): "verified",
    ("POST", "/api/v1/trash/{kind}/{item_id}/restore"): "verified",
    ("POST", "/api/v1/auth/password"): "step_up",
    ("POST", "/api/v1/auth/mfa/recovery/regenerate"): "step_up",
    ("DELETE", "/api/v1/auth/passkeys/{passkey_id}"): "step_up",
    ("GET", "/api/v1/admin/users"): "admin",
    ("POST", "/api/v1/admin/users/{user_id}/disabled"): "admin",
    ("POST", "/api/v1/admin/users/{user_id}/admin"): "admin",
    ("POST", "/api/v1/admin/users/{user_id}/reset-second-factor"): "admin",
    ("POST", "/api/v1/admin/users/{user_id}/password-reset"): "admin",
    ("POST", "/api/v1/admin/invites"): "admin",
    ("GET", "/api/v1/admin/invites"): "admin",
    ("DELETE", "/api/v1/admin/invites/{invite_id}"): "admin",
    ("GET", "/api/v1/admin/plugins"): "admin",
    ("POST", "/api/v1/admin/plugins/{plugin_id}/enabled"): "admin",
}

# Bodies that pass validation, so checks inside services (step-up) are reached.
BODIES: dict[tuple[str, str], object] = {
    ("POST", "/api/v1/projects/{project_id}/share-links"): {"name": "Garage", "files_view": True},
    ("POST", "/api/v1/share/open"): {"token": "phv_shr_not-a-real-link", "name": "Dave"},
    ("POST", "/api/v1/share/tasks/{task_id}"): {"done": True},
    ("POST", "/api/v1/share/list-items/{item_id}"): {"checked": True},
    ("POST", "/api/v1/share/notes/{note_id}/add"): {"text": "Oil changed"},
    ("PUT", "/api/v1/experiments/{name}"): {"opted_in": True},
    ("PUT", "/api/v1/admin/experiments"): {"enabled": False},
    ("POST", "/api/v1/lists/{list_id}/template"): {"name": "Hardware run"},
    ("POST", "/api/v1/projects/{project_id}/tasks/template"): {"name": "Winterizing"},
    ("POST", "/api/v1/templates/{template_id}/use"): {
        "project_id": "01a0e7bd-1966-744c-8bdd-6c09370f1826"
    },
    ("PATCH", "/api/v1/templates/{template_id}"): {"name": "Hardware run"},
    ("PATCH", "/api/v1/costs/{cost_id}"): {"store": "Hardware store"},
    ("POST", "/api/v1/costs/{cost_id}/items"): {"items": [{"text": "Hose clamps"}]},
    ("PATCH", "/api/v1/cost-items/{item_id}"): {"text": "Hose clamps"},
    ("PUT", "/api/v1/projects/{project_id}/layout"): {"tiles": [{"kind": "notes"}]},
    ("POST", "/api/v1/auth/password"): {
        "current_password": "definitely not it",
        "new_password": "x" * 20,
    },
    ("POST", "/api/v1/admin/users/{user_id}/disabled"): {"value": False},
    ("POST", "/api/v1/admin/users/{user_id}/admin"): {"value": False},
    ("POST", "/api/v1/admin/invites"): {},
    ("POST", "/api/v1/password-reset/check"): {"token": "phv_rst_EXAMPLE"},
    ("POST", "/api/v1/password-reset"): {"token": "phv_rst_EXAMPLE", "password": "x"},
    ("POST", "/api/v1/admin/plugins/{plugin_id}/enabled"): {"value": False},
    ("POST", "/api/v1/projects"): {"title": "Matrix test project"},
    ("POST", "/api/v1/projects/{project_id}/tasks"): {"title": "Matrix test task"},
    ("POST", "/api/v1/projects/{project_id}/lists"): {"title": "Matrix list"},
    ("POST", "/api/v1/lists/{list_id}/items"): {"text": "Matrix item"},
    ("POST", "/api/v1/lists/{list_id}/items/bulk"): {"texts": ["Matrix bulk"]},
    ("POST", "/api/v1/lists/{list_id}/move-items"): {
        "item_ids": ["00000000-0000-7000-8000-000000000000"],
        "to_list_id": "00000000-0000-7000-8000-000000000000",
    },
    ("POST", "/api/v1/projects/{project_id}/notes"): {"title": "Matrix note"},
    ("POST", "/api/v1/notes/{note_id}/archive"): {"archived": False},
    ("PUT", "/api/v1/notification-settings"): {"prefs": {"tasks": "app"}},
    ("POST", "/api/v1/push/devices"): {
        "endpoint": "https://fcm.googleapis.com/fcm/send/EXAMPLE",
        "p256dh": "EXAMPLE-not-a-key",
        "auth": "EXAMPLE-not-a-key",
    },
    ("POST", "/api/v1/push/forget"): {"endpoint": "https://fcm.googleapis.com/fcm/send/EXAMPLE"},
    ("PUT", "/api/v1/presence"): {"hidden": False},
    ("PUT", "/api/v1/onboarding"): {"welcome_done": True},
    ("PUT", "/api/v1/tasks/{task_id}/chore"): {"assignee_id": None},
    ("POST", "/api/v1/sync/push"): {"done": []},
    ("POST", "/oauth/register"): {"redirect_uris": ["https://ai.example.com/callback"]},
    ("POST", "/api/v1/folders"): {"name": "Cars"},
    ("PUT", "/api/v1/projects/{project_id}/folder"): {"folder_id": None},
    ("POST", "/api/v1/oauth/requests/{request_id}/approve"): {"scope": "read"},
    ("PATCH", "/api/v1/ai/connections/{grant_id}"): {"scope": "read", "write_mode": "approve"},
    ("PUT", "/api/v1/ai/connections/{grant_id}/rate-limit"): {"hours": 0},
    ("POST", "/api/v1/keys"): {"kind": "sync", "label": "Matrix"},
    ("PUT", "/api/v1/keys/feed-details"): {"details": False},
    ("PUT", "/api/v1/lists/{list_id}/sync"): {"reminders_name": None},
    ("POST", "/api/v1/tasks/{task_id}/submissions"): {"note": ""},
    ("POST", "/api/v1/submissions/{submission_id}/review"): {"approve": True},
    ("POST", "/api/v1/conversations"): {"people": ["00000000-0000-7000-8000-000000000000"]},
    ("PATCH", "/api/v1/conversations/{conversation_id}"): {"title": "Matrix group"},
    ("POST", "/api/v1/conversations/{conversation_id}/messages"): {"body": "Matrix hello"},
    ("POST", "/api/v1/conversations/{conversation_id}/members"): {
        "user_id": "00000000-0000-7000-8000-000000000000"
    },
    ("PUT", "/api/v1/assets/{asset_id}/distance-unit"): {"unit": "km"},
    ("POST", "/api/v1/assets/{asset_id}/readings"): {"read_on": "2026-10-02", "distance": "1"},
    ("POST", "/api/v1/assets/{asset_id}/service-schedules"): {"name": "Oil", "every_months": 12},
    ("PUT", "/api/v1/service-schedules/{schedule_id}"): {"name": "Oil", "every_months": 12},
    ("POST", "/api/v1/assets/{asset_id}/service-records"): {
        "title": "Oil",
        "done_on": "2026-10-02",
    },
    ("PUT", "/api/v1/notes/{note_id}"): {"title": "Matrix note", "content": {"type": "doc"}},
    ("POST", "/api/v1/notes/{note_id}/checklist"): {"index": 0, "text": "x", "checked": True},
    ("POST", "/api/v1/assets"): {"name": "Matrix boat", "kind": "boat"},
    ("PUT", "/api/v1/assets/{asset_id}"): {"name": "Matrix boat", "kind": "boat"},
    ("PUT", "/api/v1/projects/{project_id}/asset"): {"asset_id": None},
    ("POST", "/api/v1/contacts"): {"name": "Matrix plumber"},
    ("PUT", "/api/v1/tasks/{task_id}/needs"): {"item_ids": []},
    ("PUT", "/api/v1/contacts/{contact_id}"): {"name": "Matrix plumber"},
    ("POST", "/api/v1/projects/{project_id}/quotes"): {"title": "Matrix quote"},
    ("PATCH", "/api/v1/quotes/{quote_id}"): {"status": "received"},
    ("POST", "/api/v1/projects/{project_id}/costs"): {"description": "Paint", "amount_cents": 100},
}

# Expected outcome per principal: "ok" means authorization passed (any status except
# 401/403, and except 404 where 404 is the denial).
EXPECT: dict[str, dict[str, object]] = {
    "public": {
        p: "ok" for p in ("anon", "partial", "stale", "fresh", "admin_stale", "admin_fresh")
    },
    "public_origin": {
        p: "ok" for p in ("anon", "partial", "stale", "fresh", "admin_stale", "admin_fresh")
    },
    "partial": {
        "anon": 401,
        "partial": "ok",
        "stale": "ok",
        "fresh": "ok",
        "admin_stale": "ok",
        "admin_fresh": "ok",
    },
    "enroll": {
        "anon": 401,
        "partial": 403,
        "stale": 403,
        "fresh": "ok",
        "admin_stale": 403,
        "admin_fresh": "ok",
    },
    "verified": {
        "anon": 401,
        "partial": 403,
        "stale": "ok",
        "fresh": "ok",
        "admin_stale": "ok",
        "admin_fresh": "ok",
    },
    "step_up": {
        "anon": 401,
        "partial": 403,
        "stale": 403,
        "fresh": "ok",
        "admin_stale": 403,
        "admin_fresh": "ok",
    },
    "share": {p: 401 for p in ("anon", "partial", "stale", "fresh", "admin_stale", "admin_fresh")},
    "sync": {p: 401 for p in ("anon", "partial", "stale", "fresh", "admin_stale", "admin_fresh")},
    "mcp": {p: 401 for p in ("anon", "partial", "stale", "fresh", "admin_stale", "admin_fresh")},
    "upload": {p: 401 for p in ("anon", "partial", "stale", "fresh", "admin_stale", "admin_fresh")},
    "app_only": {
        "anon": 401,
        "partial": 403,
        "stale": 403,
        "fresh": 403,
        "admin_stale": 403,
        "admin_fresh": 403,
    },
    "admin": {
        "anon": 401,
        "partial": 404,
        "stale": 404,
        "fresh": 404,
        "admin_stale": 403,
        "admin_fresh": "ok",
    },
}

# Which guard each class must have in its dependency chain (structural check).
GUARDS: dict[str, set[str]] = {
    "public": set(),
    "public_origin": {"require_same_origin"},
    "partial": {"require_session"},
    "enroll": {"require_session"},
    "verified": {"require_verified_session"},
    "step_up": {"require_verified_session"},
    "admin": {"require_admin", "require_admin_network"},
    "share": {"require_share_session"},
    "sync": {"require_sync_key"},
    "mcp": {"require_mcp_token"},
    "upload": {"require_upload_token"},
    "app_only": {"require_verified_session"},
}
SESSION_GUARDS = {
    "require_session",
    "require_verified_session",
    "require_admin",
    "require_share_session",
    "require_sync_key",
    "require_mcp_token",
    "require_upload_token",
}


# WebSocket routes authenticate in the handler (Origin + session cookie + second factor,
# SECURITY.md §7.15) and are exercised in tests/db/test_live.py.
WEBSOCKETS: dict[str, str] = {
    "/api/v1/live/projects/{project_id}": "verified",
    "/api/v1/live/me": "verified",
}


# Verified routes the iPhone app's token may not use (ADR 0021): 403 "Do this in PlanHaven on
# the web." Every other verified route works with it.
APP_WEB_ONLY: set[tuple[str, str]] = {
    ("GET", "/api/v1/oauth/requests/{request_id}"),
    ("POST", "/api/v1/oauth/requests/{request_id}/deny"),
    ("GET", "/api/v1/ai/connections"),
    ("PATCH", "/api/v1/ai/connections/{grant_id}"),
    ("DELETE", "/api/v1/ai/connections/{grant_id}"),
    ("PUT", "/api/v1/ai/connections/{grant_id}/rate-limit"),
    ("GET", "/api/v1/auth/sessions"),
    ("DELETE", "/api/v1/auth/sessions/{session_id}"),
    ("POST", "/api/v1/auth/sessions/revoke-others"),
    ("GET", "/api/v1/auth/passkeys"),
    ("GET", "/api/v1/keys"),
    ("DELETE", "/api/v1/keys/{key_id}"),
    ("PUT", "/api/v1/keys/feed-details"),
    ("POST", "/api/v1/projects/{project_id}/share-links"),
    ("GET", "/api/v1/account/apps"),
    ("DELETE", "/api/v1/account/apps/{grant_id}"),
}

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def app_expect(method: str, path: str) -> int | str:
    """What the iPhone app's token gets on each route: "ok" or a status."""
    cls = MATRIX[(method, path)]
    if cls in ("public", "app_only"):
        return "ok"
    if cls == "public_origin":  # the app sends no Origin
        return 403 if method in UNSAFE else "ok"
    if cls == "share":
        return 403 if method in UNSAFE else 401
    if cls in ("sync", "mcp", "upload"):
        return 401
    if cls == "verified":
        return 403 if (method, path) in APP_WEB_ONLY else "ok"
    return 403  # partial, enroll, step_up, admin

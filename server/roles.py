"""Roles and what each may do. The one place where rights are decided.

    superuser   deploys (promotes a release), manages admins; and everything an admin may do
    admin       manages users and customers (organisations, sites, profiles), sees what the platforms cost;
                and everything below
    sertius     Sertius employee: reads everything, edits customer content (entries, editions, profiles)
    customer    a customer's user: general read, plus the personalisation of the whole organisation
    site        a site's user: general read, plus the personalisation of that one site

The three Sertius roles only count when the person signed in from Sertius' own Microsoft tenant.
Personalisation only exists for organisations with personalised = true; the others read the general
edition. Approving entries and editions is a separate right, person.legal_reviewer, for Sertius roles.
"""

ROLES = ("superuser", "admin", "sertius", "customer", "site")
STAFF = ("superuser", "admin", "sertius")
RANK = {"superuser": 3, "admin": 2, "sertius": 1, "customer": 0, "site": 0}

PERMISSIONS = {
    "read_general":       set(ROLES),
    "read_all_customers": set(STAFF),
    "edit_content":       set(STAFF),
    "manage_customers":   {"superuser", "admin"},
    "manage_users":       {"superuser", "admin"},
    "manage_admins":      {"superuser"},
    "deploy":             {"superuser"},
    "read_spending":      {"superuser", "admin"},
    "read_operations":    {"superuser", "admin"},
    "view_release":       set(STAFF),
}


def effective_role(person):
    """The role that counts for this session. A Sertius role without a Sertius sign-in counts for nothing."""
    role = person.get("role")
    if role in STAFF and not person.get("staff_session"):
        return None
    return role if role in ROLES else None


def permissions(person):
    role = effective_role(person)
    perms = {p for p, roles in PERMISSIONS.items() if role in roles}
    if role in STAFF and person.get("legal_reviewer"):
        perms.add("review_legal")
    if role in ("customer", "site") and person.get("organisation_id") and person.get("personalised"):
        perms.add("read_personalisation")
    return perms


def can(person, permission):
    return bool(person) and permission in permissions(person)


def can_see_organisation(person, organisation_id):
    if can(person, "read_all_customers"):
        return True
    return effective_role(person) == "customer" and person.get("organisation_id") == organisation_id


def can_see_site(person, site_id, site_organisation_id):
    if can(person, "read_all_customers"):
        return True
    role = effective_role(person)
    if role == "customer":
        return person.get("organisation_id") == site_organisation_id
    if role == "site":
        return person.get("site_id") == site_id
    return False


def can_assign(actor, role):
    """May the actor give someone this role?"""
    if role not in ROLES:
        return False
    if role in ("superuser", "admin"):
        return can(actor, "manage_admins")
    return can(actor, "manage_users")


def can_manage_person(actor, target):
    """May the actor change or withdraw this person? Never themselves through this route, never someone
    of the same or a higher Sertius rank unless the actor is a superuser."""
    if not can(actor, "manage_users") or actor["id"] == target["id"]:
        return False
    if can(actor, "manage_admins"):
        return True
    return RANK.get(target.get("role"), 0) < RANK[effective_role(actor)]


# The staff pages, for the footer links (GET /api/me/links). Each page refuses the same permission
# server-side; a link is shown only to who may open it. Keep this list and the pages' checks in step:
# server/test_server.py checks that every page here refuses someone without the permission.
STAFF_PAGES = (
    # key,        path,                        permission
    ("people",    "/staff/admin/#people",      "manage_users"),
    ("customers", "/staff/admin/#customers",   "read_all_customers"),
    ("log",       "/staff/admin/#log",         "manage_users"),
    ("release",   "/staff/release/",           "view_release"),
    ("ops",       "/staff/ops/",               "read_operations"),
    ("spending",  "/staff/spending/",          "read_spending"),
)


def staff_pages(person):
    perms = permissions(person) if person else set()
    return [(k, path) for k, path, perm in STAFF_PAGES if perm in perms]

# Emergency procedure

For when nobody can manage the platform: the only superuser has left or is unreachable, Sertius' Microsoft sign-in is down, or an account may be compromised. Production must never depend on one person, so keep **at least two superusers** at all times; the management page and `status` below warn when there are fewer.

Everything here is done on the host, with the production `DATABASE_URL` (from the host's secret store). Having access to the host and its secrets is what authorises these steps. Every step is written to the change log (`admin_event`, actions `emergency.*`) with the operator's user name and the reason given.

## Who can do this

The people with access to the hosting account and its secret store. Keep that list to two or three named people, written down outside the platform (for example in Sertius' own procedures), together with where this file is.

## Steps

**1. Look at the situation**

```
python -m server.emergency status
```

Lists the superusers, whether their access is active, and the number of open sessions.

**2. A superuser is missing (left, unreachable, locked out)**

```
python -m server.emergency grant-superuser new.person@sertius.be --reason "Tim unreachable, release needed"
```

Makes that person superuser (and restores their access if it was withdrawn). They sign in as usual: Microsoft, with their Sertius account. Afterwards, on the management page, remove or demote the old superuser if needed.

**3. Sertius' Microsoft sign-in is out and someone must get in now**

```
python -m server.emergency link new.person@sertius.be --reason "Microsoft sign-in outage" --minutes 15
```

Prints a one-time link, valid for the given minutes (at most 60), that gives one hour of superuser access. Give it to that person yourself, by phone or in person, never by a channel others read. Opening the link shows a button; the link is spent when the button is pressed. Only an active superuser can use a link.

**4. An account may be compromised**

On the management page: withdraw the person's access (open sessions end at once). If the management page itself is not reachable:

```
python -m server.emergency end-sessions someone@sertius.be     # one person
python -m server.emergency end-sessions --all                  # everyone has to sign in again
```

Then rotate the secrets that may be affected: `SX_SECRET`, the providers' client secrets, the database password.

**5. Afterwards**

Read the change log (management page, "Change log", or `select * from admin_event where action like 'emergency.%' order by at desc`) and write down what happened and why.

## Retention clean-up by hand

The server removes old sign-in records daily. To run it by hand:

```
python -m server.emergency cleanup
```

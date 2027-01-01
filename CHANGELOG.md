# Changelog

What changed for the people who use, install or build on Tournevia. Before 1.0, a new
minor version may change the API, the file formats or the settings; each entry says
what an existing installation has to do.

## 0.11.0 — 1 January 2027

Less typing between a French spreadsheet and a checked list of deliveries.

- **Imports read dates, times and weights as French spreadsheets write them.** A date
  may be `23/09/2026`, always the day first; a time `08:30` or `8h30`, on the row's
  service date in Paris, without the UTC offset; working hours `7h30-17h`; a number
  `1 200`; and a delivery's weight `120,5`, rounded up to the next kilogram. The preview
  shows the day in words and, beside a rounded weight, what the file says. What could be
  read two ways is refused. So is a decimal in any other amount that has a unit, with the
  unit it expects: `1,2` under `volume_dm3` is usually 1.2 m³, and `3,00` under
  `height_mm` 3 m. A count, such as pallets, may be written `4,00`. In a file separated by
  commas the point is the decimal mark, so `12.000` is 12 kg. The formats documented until
  now are read as before.
- **An import names every cell it cannot read at once**, instead of the first one of
  each row, also on a row whose customer code is unknown.
- **Entrances are checked one after another.** **Check one by one**, above the
  deliveries to review, opens the first; **Confirm and next** confirms the entrance on
  the map in one click and opens the next delivery, and **Skip** leaves it for later.
  After an import for another day, **Review the imported points** opens that day and
  names the file's other days with points to review.
- **The entrance map opens at the point, close enough to read street names**, and keeps
  the zoom you choose, from one delivery to the next and after you move a pin.
- **A first start no longer fails on a slow disk.** The database could be reported ready
  while it was still preparing its files; setup then started too early and failed. Running
  the launcher again was enough to finish the installation.
- **Starting without a launcher no longer stops while it builds.** The command
  `docker compose up --build` built the same image twice at once, and Docker Desktop often
  refused one of them with `already exists`. Running the command again was enough.

### Upgrading from 0.10.0

- **Nothing to prepare.** There is no migration, no new setting and no new file. Change
  the image as in [upgrade and backout](deploy/RELEASE.md#upgrade-and-backout), which
  still takes a backup first. Starting from the new folder then recreates the database's
  container, because its health check changed; the data stays in its volume.
- **Going back to 0.10.0 needs no restore**: both versions use the same schema. Run the
  launcher with `--upgrade-image` and the 0.10.0 image, then from the 0.10.0 folder.
  [Going back](deploy/RELEASE.md#go-back-to-the-previous-version) also says how without a
  launcher.
- **API clients.** A row of an import preview has a new field, `weight_in_file`: the weight
  as the file writes it when the import rounded it up, otherwise empty.

## 0.10.0 — 1 January 2027

Corrections from a full review of 0.9.0: results that were wrong, went unnoticed or were
lost.

- **A corrected address no longer keeps the old point.** Changing the address or the
  customer of a delivery, a customer or a depot without moving its pin clears its
  review, in the forms and in a CSV import. An import looks the new address up again,
  or takes the entrance of the customer the row now names, and says which points to
  check. Case, accents, punctuation and spacing do not make a new address.
- **A delivery can be confirmed at its customer's entrance by itself**, also when that
  entrance still waits for its review. The box used to come back unticked.
- **Truck travel times are longer.** Trucks over 3.5 t were timed at up to 120 km/h on
  motorways; they are now planned at 90 km/h at most, and may take another road where a
  motorway no longer saves time. Expect earlier departures and longer days outside towns.
- **Extra travel time**, a new setting under **Settings › Calculation**: a percentage
  from 0 to 100, 0 by default, added to every travel time of new calculations, for
  companies whose days take longer than the estimates, which know no traffic.
- **Long calculations no longer stop at a ten-second routing request.** The limit is now
  30 seconds. A routing service that is still too slow is reported as such, with what to
  do, instead of asking the planner to correct records.
- **A failed recalculation leaves the plan's routes as they were.** The plan used to
  become invalid, although its routes were untouched. The moves are offered again as
  unsaved changes. A Ready plan is then a Draft: mark it ready again.
- **Previous routes**: a plan keeps the routes its last change replaced and can go back
  to them.
- **A plan stays valid when a change does not concern it**, such as a vehicle's hours on
  another day. When it does, the plan names the records that changed.
- **Forgotten deliveries are named**: a plan lists the day's active deliveries that are
  neither in it nor on a route of another Ready plan that can stay Ready beside it.
- **Routes longer than six hours are pointed out** before **Mark ready** and on the route
  sheet, because Tournevia plans no breaks.
- **An import no longer overwrites a change made after its preview**; it asks for a new
  preview. A row without a delivery number that repeats a saved delivery is pointed out,
  and one saved by somebody else after the preview stops the import.
- **Unsaved moves survive the end of a session.** Signing in again as the same user
  returns to them. When another user has signed in, from another tab too, the browser
  forgets them.
- **Changing the planning date no longer keeps the open plan on screen**, which could
  happen after a reload or an opened link: one day's routes under another day's date.
- **A link always opens the plan it names**, and asks before it discards unsaved moves on
  another plan of the same day.
- **Display.** The import preview names a changed depot, start or end in words, and the
  hours above the routes no longer overlap on a narrow screen.
- **Erasure finds copies in saved plans** by delivery number and customer code, also for
  a delivery that was deleted or given to another customer.

### Upgrading from 0.9.0

- **Which folder to use.** Build or pull the 0.10.0 image under a new name, never under the
  name already in use. Then run the launcher **of the installed version, from its own
  folder**, with `--upgrade-image NEW_IMAGE`: it takes the backup first, and each version
  backs up only its own schema. By hand, run `database_backup.py backup` from the 0.9.0
  source too. Afterwards use the 0.10.0 folder for everything, scheduled backups included:
  the 0.9.0 backup command refuses the migrated database. See
  [upgrade and backout](deploy/RELEASE.md#upgrade-and-backout).
- **Database.** Migration `0018_travel_times` runs during setup. It adds two columns and
  gives plans whose last change had failed the state of their saved routes back. After it
  runs, 0.9.0 cannot use the database: going back means restoring the backup, without the
  work saved since. [Going back](deploy/RELEASE.md#go-back-to-the-previous-version) has the
  steps.
- **Saved plans** keep their travel times. A manual change of an older plan recalculates
  it with the 90 km/h limit (extra travel time applies only to new calculations) and can
  make a tight plan late; calculate the day again then.
- **API clients.** Plans have new fields (`changed_sources`, `left_out`,
  `has_previous_result`); `input_data` and `GET /api/v1/configuration` have
  `travel_time_extra_percent`. After a failed edit, `validation` is that of the saved
  result instead of `FAIL` and `result_stale` is false: read `edit_error`. An update
  that changes the address or customer of a record without moving its point returns
  `reviewed: false`; a second update confirms the point. Import previews give each row a
  `version` and have three more warning codes (`REVIEW_AGAIN`, `ALREADY_SAVED`,
  `CUSTOMER_ADDRESS_DIFFERS`). Failed jobs can report `ENGINE_TIMEOUT` and `JOB_TIMEOUT`
  where they reported `ENGINE_FAILED`. When the sources of a plan changed, `412
  SOURCE_CHANGED` names up to ten of them in `identifiers`. New: `PUT
  /api/v1/workspace/travel-time`; `POST /api/v1/plans/{id}/restore-previous`, which
  answers `409 NO_PREVIOUS_RESULT` when there is nothing to go back to; and the optional
  `versions` of `POST /api/v1/imports/{kind}`, with which an import answers `412
  IMPORT_CHANGED` when a record changed since its preview.

## 0.9.0 — 18 December 2026

Hardening from a code review of sign-in, accounts and deployment. No finding was a way
into another company's data; the two most serious ones were ways to deny service.

- **A flood of sign-ins no longer stalls the application.** At most eight sign-ins are
  in progress at once; one more is answered `503 SIGN_IN_BUSY` at once, before it uses
  the database. Signed-in users keep working while sign-in is saturated. The proxy
  counts an IPv6 visitor as its /64 block, as the application now does.
- **Guessing at a username no longer locks its owner out.** A browser that has signed
  in to an account keeps a device cookie (`__Host-vrp_device`, 180 days) and answers
  for its own failed attempts only. The limit of 50 failures per username still closes
  the account to browsers that never signed in to it.
- **Changing users asks for the administrator's password again.** Creating a user,
  changing a name, role or active state, and setting another user's password need
  `current_password` in the request; the **Users** screen has a field for it. A session
  left open is no longer enough to create an administrator.
- **Account events are logged**, by user ID and without usernames or addresses:
  sign-ins, failed and refused attempts, sign-outs, password changes and every change
  to a user.
- **The page connects only to the map's hosts.** The Content-Security-Policy allowed
  images and connections to any HTTPS host; it now names the map style's origin and
  the origins in the new `MAP_ORIGINS` setting.
- Behind an existing HTTPS proxy, `PROXY_TRUSTED_FILE` can name the proxy as the only
  container believed about a visitor's address; by default every container on the
  proxy's network still is. See
  [behind an existing HTTPS proxy](deploy/README.md#behind-an-existing-https-proxy).
- A plan search for `%` or `_` matches those characters instead of every plan.
- The launchers accept an emptied `SETUP_TOKEN`; the guide now says to empty it after
  setup, and that a backup without `--encrypt-to` is plaintext.
- **Dependencies updated.** The image builds the frontend with Node 26 and runs
  FastAPI 0.165.0 (Starlette 1.10.0), SQLAlchemy 2.1.9, pydantic 2.14.4,
  psycopg 3.3.9, uvicorn 0.55.0, Alembic 1.20.1, pydantic-settings 2.16.4 and
  React 19.3.1. FastAPI now installs `opentelemetry-api`
  (Apache-2.0); no OpenTelemetry SDK or exporter is installed. The development
  linter is eslint 10.16.0, which clears an advisory in its `minimatch` dependency
  (GHSA-g3hv-75wg-m249); that package was never part of the built application.
- `scripts/refresh_lock.py` rewrites `backend/requirements.lock` from
  `backend/requirements.txt`, a step that was done by hand before.

### Upgrading from 0.8.1

- **API clients.** `POST /api/v1/users`, `PUT /api/v1/users/{id}` and
  `POST /api/v1/users/{id}/password` refuse a request without `current_password`.
  Failed current passwords are counted per user (`429 PASSWORD_THROTTLED`) and no
  longer count toward the sign-in limits. `POST /api/v1/session` can answer `503`.
- **Map style.** With the default style, nothing to do. With your own `MAP_STYLE_URL`
  whose tiles, fonts or sprites come from other hosts, list those origins in
  `MAP_ORIGINS`, or the map stays empty.
- **Behind an existing HTTPS proxy.** The proxy overlay mounts one more file,
  `deploy/nginx.trusted-proxies.conf`. Rerunning the launcher, or `docker compose up -d`
  with the overlay from this version, is enough.
- **Database.** There is no migration.

## 0.8.1 — 18 November 2026

A correction to how routing graphs are built. The application itself is unchanged
apart from its version number.

- **Road weight limits tagged `maxweightrating` are kept.** Valhalla reads a road's
  gross-weight limit from the `maxweight` tag only, and France's roads in OpenStreetMap
  now carry it as `maxweightrating` (`maxweight` was removed on 7 November 2026). A
  graph built with 0.8.0 from a later extract has none of these limits: a 19-tonne
  truck is routed over roads limited to 15 tonnes. `deploy/build_graph.py` now builds
  with a tag file that reads both tags; see
  [weight limits tagged `maxweightrating`](deploy/README.md#weight-limits-tagged-maxweightrating).
- `scripts/create_engine_fixtures.py` writes the planning fixture with dated vehicle
  windows again. Since vehicles gained weekly hours it wrote a file that the frontend
  build rejects, which stopped the weekly real-roads workflow at the image build.

### Upgrading from 0.8.0

- **Routing graph.** Rebuild any graph built from an extract downloaded after
  7 November 2026; a graph made by `scripts/prepare_routing.py` records that date as
  `downloaded_on` in `deploy/runtime/region/source.json`. Stop the workspace or router
  that uses the graph, rename `deploy/runtime/region`, and run
  `python scripts/prepare_routing.py` from this version: it reuses the extract already
  downloaded and builds a new graph, which the workspace uses when it starts again.
  Plans calculated on the old graph are not recalculated: calculate again those whose
  heavy vehicles may have used a weight-limited road.
- **Database and image.** There is no migration. Switching the application image is
  optional; `--upgrade-image tournevia-app:TAG` does it, with a backup first.
- **Engine tests.** The artificial restriction graph has a new road:
  `scripts/create_engine_fixtures.py` now rewrites its file, and its graph must be
  built again in an empty `deploy/runtime/restrictions`.

## 0.8.0 — 15 November 2026

The first tagged release. Everything built so far is in it; the earlier numbers
(0.2 to 0.8, September 2026) were development milestones that were never tagged or
distributed. The limits of this version are listed in the
[README](README.md#what-it-does-not-do): it has been tested on fictional workloads,
not yet accepted against a real operator's fleet and working day.

### Planning

- A day of deliveries is planned for a company's own fleet: vehicles leave loaded
  from a depot or another place, deliver and end where they are told to. Each delivery
  can have a service window, a service duration, a priority, required equipment and
  the depot it ships from; each vehicle has weekly working hours, days off, five
  capacities, its dimensions and weights, and optional limits on stops, distance and
  driving time.
- Travel times and distances come from Valhalla on OpenStreetMap data, in both
  directions, with each truck's dimensions; VROOM assigns and orders the stops for
  the shortest travel time or the lowest modeled travel cost.
- An independent validator recomputes the schedule, loads, equipment and limits of
  every result from its final road legs. A plan with a known violation cannot be
  marked Ready.
- A company-wide safety margin (15 minutes by default) plans each delivery to start
  that long before its window closes.
- One calculation takes up to 25 vehicles, 250 deliveries and 3 truck profiles. A
  selection wider than `MATRIX_MAX_KM` (200 km by default) is refused before it is
  queued, naming the two farthest places. A delivery whose pin has no road its trucks
  can use within 50 m is left unassigned and named.
- A dispatcher reviews routes on the map, moves a stop to another vehicle or
  position, recalculates that sequence on the roads and marks the plan Ready. Only
  one Ready plan per day may dispatch a given vehicle or delivery.
- A Ready plan gives a dispatch CSV file and printable route sheets, one page per
  vehicle, with links that open each stop in a navigation app.

### Entering data

- CSV import of vehicles and deliveries with a preview before anything is saved:
  each row is marked New, Changed or Unchanged, and rows to check are listed with
  the reason. Files saved by a spreadsheet set to French conventions (semicolons,
  decimal commas) are read as they are.
- Saved customers, whose reviewed vehicle entrance is reused by their deliveries.
- Delivery numbers given by the server in a format the company chooses.
- Several depots and other places, such as a driver's home, each found by its address
  and reviewed on the map.
- Optional address lookup for France, through IGN's public service or the
  installation's own geocoder; it is off until an administrator turns it on.
- A setup guide after first use, and example deliveries and vehicles to try a
  calculation before entering your own.

### Interface and accounts

- English and French, light and dark themes, and layouts for a desktop, a tablet and a
  phone.
- Named accounts with administrator and planner roles, Argon2 password hashing,
  revocable sessions, CSRF protection and sign-in limits per user and address.
- Work in progress is kept when a session expires, and questions that discard work
  open in the application's own dialog.

### Installing and operating

- `scripts/prepare_routing.py` downloads the Île-de-France road data and builds its
  routing graph; `scripts/start_local.py` starts a private workspace on one computer;
  `scripts/start_server.py` starts a shared installation with HTTPS from your own
  certificate, or behind an existing reverse proxy such as Traefik.
- The road router can run inside the installation, on the Île-de-France graph or on
  one built for all of France.
- The API and the worker use a restricted database role; migrations run under a
  separate one. Backups, restore into a fresh database, a tested cutover to the
  restored copy, optional encryption of backups, and commands that purge or erase old
  data are included.
- Optional token-protected Prometheus metrics with example alert rules, a system
  status shown on the planning screen, and bounded, redacted logs.
- The API contract, the JSON schemas, the TypeScript types, the form limits and the
  CSV columns are generated from the application models.
- A release is a source kit with a checksum manifest, software bills of materials
  and optional signatures. Pushing a version tag also builds the application image
  and publishes it; see [release kits](deploy/RELEASE.md).

### Names

- Docker images are named `tournevia-app`, `tournevia-vroom` and
  `tournevia-engine-test`, the Compose project `tournevia-community`, the router
  containers in the guides `tournevia-valhalla…`, and release kits
  `tournevia-VERSION-REVISION.zip`. They used the prefix `france-vrp-`.
- The JSON schemas' `$id` values start with `https://schemas.invalid/tournevia/`.
- Database and role names (`vrp`, `vrp_owner`, `vrp_app`) are unchanged.

### Upgrading an installation made from an earlier build

- **Images.** Build the images under their new names as the README shows, or name the
  ones you have: `docker tag france-vrp-vroom:1.14.0 tournevia-vroom:1.14.0`. A
  workspace made by a launcher keeps the image recorded in its folder until you run
  the launcher with `--upgrade-image tournevia-app:TAG`, which takes a backup first.
- **Compose project.** An installation started by hand with
  `deploy/docker-compose.example.yml` must add `-p france-vrp-community` to its
  Compose commands; without it, Compose creates a new, empty project beside the old
  one. Workspaces made by the launchers carry their own project name and are not
  affected.
- **Router containers.** Containers you started under the old names
  (`france-vrp-valhalla` and the others) keep working; use their old names with
  `docker start` and `docker stop`, or recreate them with the commands in the guide.
- **Database.** Migrations `0008` to `0017` run during setup. After
  `0012_weekly_hours`, a vehicle keeps its former dated availability as an exception
  on that date and has no weekly hours: set each vehicle's week once in Fleet. The
  vehicle CSV has one column per weekday instead of `available_start,available_end`.
- **Sample workspaces.** A sample workspace created by first-use setup becomes a
  company workspace whose vehicles and deliveries are marked as examples.

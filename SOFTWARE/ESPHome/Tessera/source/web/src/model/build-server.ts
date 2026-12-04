// What follows from a build server's view (the add-on's build_server.py, docs/BUILDS.md "When it builds here instead")
// for more than one place of the page: its card (BuildServerCard) and the Builds row of Settings (AppSettingsView).
import type { BuildServerView } from "../types";

/** The server could not install the ESPHome Tessera builds with: the last build fell back for it and none runs now.
 * Every build runs here until the server is updated. */
export const needsUpdate = (view: BuildServerView | undefined | null) =>
  Boolean(view?.server && !view.building && view.last?.where === "here" && view.last.reason === "provision");

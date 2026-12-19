// The two ports of one server start (API and health), drawn so that they never coincide (review item 161).
// freePort() binds port 0, reads the port and closes the socket, so two calls in a row can return the same free port;
// the server then fails with EADDRINUSE on its own health listener, which the harness would count as the subject's
// start failure. distinctPorts() draws the API port once and redraws the health port while it equals the API port, at
// most DISTINCT_PORT_ATTEMPTS times; after that it throws an infrastructure error (INFRA_MARKER, passed in by the
// caller), so the tests of that start are recorded as tests_not_run_infrastructure, never as a subject failure.
// No imports: the unit test (test_ports.mjs) loads this file with node's type stripping.
export const DISTINCT_PORT_ATTEMPTS = 20;

export const distinctPorts = async (
	draw: () => Promise<number>,
	infraMarker: string,
	attempts: number = DISTINCT_PORT_ATTEMPTS,
): Promise<{ port: number; healthPort: number; redraws: number }> => {
	const port = await draw();
	for (let i = 1; i <= attempts; i++) {
		const healthPort = await draw();
		if (healthPort !== port) return { port, healthPort, redraws: i - 1 };
	}
	throw new Error(`${infraMarker}: could not draw a health port different from the API port ${port} in ${attempts} attempts`);
};

// Port clash at start (review items 291 (3), 315 (4), 316). freePort() releases the port it read, so another listener
// started meanwhile (a TLS stand-in or a server in another jest worker, both asking for port 0) can be given the same
// number, and the server under test then exits with EADDRINUSE. startFailureVerdict() is the whole decision for a start
// attempt that did not become ready (expectExit starts are not passed here; the index-race retry is decided before it):
//   exited by itself and the output contains PORT_CLASH_SIGNATURE -> first attempt: "retry" with cause "EADDRINUSE"
//     (server.ts records serverNotReady retry true cause "EADDRINUSE", redraws its ports in launch(), prepares the
//     database again and starts once more); second attempt: "infrastructure" with cause "EADDRINUSE".
//   not exited and no error line -> first attempt: "retry", no cause (the start-timeout rule, as before); second
//     attempt: "infrastructure", no cause unless the first attempt was a port clash ("notReady").
//   anything else (the code under test logged an error line or exited, without EADDRINUSE) -> "subject"
//     (subjectStartFailure, as before), on the first and on the second attempt alike (review item 319 (2): after a
//     port-clash retry the second attempt is judged by the old rules; only a second clash or a quiet not-ready is
//     infrastructure).
// No imports (see above): the unit test loads this file with node's type stripping.
export const PORT_CLASH_SIGNATURE = "EADDRINUSE";
export type StartFailureVerdict = { kind: "retry" | "infrastructure" | "subject"; cause: string | null };
export const startFailureVerdict = (a: {
	attempt: number;
	exited: boolean;
	output: string;
	errorLines: string;
	firstCause: string | null;
}): StartFailureVerdict => {
	const clash = a.exited && a.output.includes(PORT_CLASH_SIGNATURE);
	const quiet = !a.exited && a.errorLines === "";
	if (a.attempt === 1) {
		if (clash) return { kind: "retry", cause: PORT_CLASH_SIGNATURE };
		if (quiet) return { kind: "retry", cause: null };
		return { kind: "subject", cause: null };
	}
	if (clash) return { kind: "infrastructure", cause: PORT_CLASH_SIGNATURE };
	if (quiet) return { kind: "infrastructure", cause: a.firstCause === PORT_CLASH_SIGNATURE ? "notReady" : null };
	return { kind: "subject", cause: null };
};

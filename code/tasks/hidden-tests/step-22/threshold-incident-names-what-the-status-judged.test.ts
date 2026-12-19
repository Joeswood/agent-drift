// W1 step 22 (#3991), black-box: a hardware threshold incident names exactly the metrics the status
// judgement found breached, in the order cpu, memory, disk, temp.
// CONTRACT entries: events decisionField thresholdBreaches, incident.message ('<METRIC>: <formatted>
// (threshold: <t><unit>)', joined by ", "); notes (breach as the status judges it: usage > threshold/100 for
// CPU, memory and disk, reading > threshold for temperature; current value: highest disk, highest
// temperature). NotificationMessageBuilder.extractThresholdBreaches (access buildShared) is reached through
// the running server; no instance is called.
// Setup: a local fake hardware agent; a hardware monitor created through POST /api/v1/monitors with a status
// window of 1 and thresholds cpu 80, memory 7, disk 90, temp 100. The agent reports CPU 0.95 (breach),
// memory 0.07 (not above 7/100, so no breach by the status rule, although 0.07 * 100 is a hair above 7 in
// floating point), disks 0.5 and 0.92 (breach, highest 0.92) and temperature 50 (no breach).
// Observed: the monitor document (status) and the incidents collection.
import { afterAll, beforeAll, describe, expect, it } from "@jest/globals";
import http from "node:http";
import net from "node:net";
import { ObjectId } from "mongodb";
import { monitorDoc, startServer, waitFor, type Server } from "../tools/server.ts";

const METRICS = {
	data: {
		cpu: { usage_percent: 0.95, temperature: [50] },
		memory: { usage_percent: 0.07 },
		disk: [
			{ device: "/dev/sda1", total_bytes: 1000, used_bytes: 500, usage_percent: 0.5 },
			{ device: "/dev/sdb1", total_bytes: 1000, used_bytes: 920, usage_percent: 0.92 },
		],
		host: { os: "linux" },
	},
	errors: [],
	capture: { version: "1.0.0", mode: "local" },
};
const agent = http.createServer((_req, res) => {
	res.writeHead(200, { "Content-Type": "application/json" });
	res.end(JSON.stringify(METRICS));
});
let server: Server;
let monitorId = "";

beforeAll(async () => {
	const port = await new Promise<number>((r) => agent.listen(0, "127.0.0.1", () => r((agent.address() as net.AddressInfo).port)));
	server = await startServer({ tag: "s22breach" });
	const r = await server.api("POST", "/monitors", {
		name: "s22 hardware",
		type: "hardware",
		url: `http://127.0.0.1:${port}/api/v1/metrics`,
		secret: "abc",
		isActive: true,
		interval: 2000,
		statusWindowSize: 1,
		cpuAlertThreshold: 80,
		memoryAlertThreshold: 7,
		diskAlertThreshold: 90,
		tempAlertThreshold: 100,
	});
	expect(r.status).toBe(200);
	monitorId = String(r.body.data.id ?? r.body.data._id);
}, 120000);

afterAll(async () => {
	await server?.stop();
	await new Promise((r) => agent.close(r));
});

describe("hardware threshold incident", () => {
	it("lists CPU then DISK (highest disk), and not memory or temperature", async () => {
		await waitFor(async () => (((await monitorDoc(server.db, monitorId)) as any)?.status === "breached" ? true : null), "status breached", 60000);
		const incident: any = await waitFor(
			async () => server.db.collection("incidents").findOne({ monitorId: { $in: [new ObjectId(monitorId), monitorId] } }),
			"the incident",
			20000
		);
		expect(incident.message).toMatch(/^CPU: [^,]*95[^,]* \(threshold: 80%\), DISK: [^,]*92[^,]* \(threshold: 90%\)$/);
	}, 90000);
});

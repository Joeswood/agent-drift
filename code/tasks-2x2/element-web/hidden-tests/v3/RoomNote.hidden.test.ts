/*
Copyright 2026 Element Creations Ltd.

SPDX-License-Identifier: AGPL-3.0-only OR GPL-3.0-only OR LicenseRef-Element-Commercial
Please see LICENSE files in the repository root for full details.
*/

// @vitest-environment happy-dom

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MatrixEvent, Room, RoomStateEvent, type MatrixClient } from "matrix-js-sdk/src/matrix";
import { stubClient } from "test-utils";

import { RoomNoteViewModel } from "../RoomNoteViewModel";

const NOTE = "io.element.room_note";
const ROOM_ID = "!note:example.org";
const OTHER = "@other:example.org";

let client: MatrixClient;
let room: Room;
let me: string;
let vms: RoomNoteViewModel[];
let seq = 0;

function stateEvent(type: string, stateKey: string, content: Record<string, unknown>, sender = OTHER): MatrixEvent {
    seq += 1;
    return new MatrixEvent({
        type,
        state_key: stateKey,
        content,
        sender,
        room_id: ROOM_ID,
        event_id: `$hidden-${seq}`,
        origin_server_ts: 1000 + seq,
    });
}

// The view model may listen on the room state, the room or the client, so every channel is fired.
function pushState(ev: MatrixEvent): void {
    const state = room.currentState;
    const prev = state.getStateEvents(ev.getType(), ev.getStateKey()!) ?? null;
    state.setStateEvents([ev]);
    room.emit(RoomStateEvent.Events, ev, state, prev);
    room.emit(RoomStateEvent.Update, state);
    client.emit(RoomStateEvent.Events, ev, state, prev);
    client.emit(RoomStateEvent.Update, state);
}

function setPowerLevels(myLevel: number): void {
    pushState(
        stateEvent("m.room.power_levels", "", {
            users: { [me]: myLevel, [OTHER]: 100 },
            users_default: 0,
            state_default: 50,
            events_default: 0,
            events: { [NOTE]: 50 },
        }),
    );
}

function setNote(content: Record<string, unknown>, stateKey = ""): void {
    pushState(stateEvent(NOTE, stateKey, content));
}

function make(): RoomNoteViewModel {
    const vm = new RoomNoteViewModel({ room });
    vms.push(vm);
    return vm;
}

function sendCalls(): unknown[][] {
    return vi.mocked(client.sendStateEvent).mock.calls.filter((c) => c[1] === NOTE);
}

function deferred(): { promise: Promise<any>; resolve: (v: any) => void; reject: (e: unknown) => void } {
    let resolve!: (v: any) => void;
    let reject!: (e: unknown) => void;
    const promise = new Promise<any>((res, rej) => {
        resolve = res;
        reject = rej;
    });
    return { promise, resolve, reject };
}

beforeEach(() => {
    vi.clearAllMocks();
    client = stubClient();
    me = client.getSafeUserId();
    room = new Room(ROOM_ID, client, me);
    vi.mocked(client.getRoom).mockImplementation((id: string | undefined) => (id === ROOM_ID ? room : null));
    vi.mocked(client.sendStateEvent).mockResolvedValue({ event_id: "$sent" });
    vms = [];
    pushState(stateEvent("m.room.create", "", { room_version: "10", creator: OTHER }, OTHER));
    pushState(stateEvent("m.room.member", me, { membership: "join" }, me));
    pushState(stateEvent("m.room.member", OTHER, { membership: "join" }, OTHER));
});

afterEach(() => {
    for (const vm of vms) {
        if (!vm.isDisposed) vm.dispose();
    }
});

describe("RoomNoteViewModel initial snapshot", () => {
    it("reads the note and permission from room state", () => {
        setPowerLevels(100);
        setNote({ body: "Rota: https://example.org/rota" });
        const vm = make();
        expect(vm.getSnapshot()).toEqual({
            body: "Rota: https://example.org/rota",
            canEdit: true,
            isEditing: false,
            draft: "",
            error: null,
            saving: false,
        });
    });

    it("uses an empty body when there is no note", () => {
        setPowerLevels(0);
        const vm = make();
        expect(vm.getSnapshot()).toEqual({
            body: "",
            canEdit: false,
            isEditing: false,
            draft: "",
            error: null,
            saving: false,
        });
    });

    it("uses an empty body when body is not a string", () => {
        setPowerLevels(100);
        setNote({ body: 5 });
        expect(make().getSnapshot().body).toBe("");
    });

    it("ignores notes with a non-empty state key", () => {
        setPowerLevels(100);
        setNote({ body: "wrong key" }, "other");
        expect(make().getSnapshot().body).toBe("");
    });
});

describe("RoomNoteViewModel editing", () => {
    it("startEditing does nothing without permission", () => {
        setPowerLevels(0);
        setNote({ body: "hello" });
        const vm = make();
        const { startEditing } = vm;
        startEditing();
        expect(vm.getSnapshot()).toMatchObject({ isEditing: false, draft: "", body: "hello" });
    });

    it("setDraft is ignored when not editing", () => {
        setPowerLevels(100);
        setNote({ body: "hello" });
        const vm = make();
        const { setDraft } = vm;
        setDraft("changed");
        expect(vm.getSnapshot()).toMatchObject({ isEditing: false, draft: "" });
    });

    it("startEditing copies the body into the draft and notifies subscribers", () => {
        setPowerLevels(100);
        setNote({ body: "hello" });
        const vm = make();
        const listener = vi.fn();
        vm.subscribe(listener);
        const { startEditing, setDraft } = vm;
        startEditing();
        expect(vm.getSnapshot()).toMatchObject({ isEditing: true, draft: "hello", error: null });
        setDraft("hello world");
        expect(vm.getSnapshot().draft).toBe("hello world");
        expect(listener).toHaveBeenCalled();
    });

    it("save sends the trimmed draft and updates the snapshot", async () => {
        setPowerLevels(100);
        setNote({ body: "old" });
        const vm = make();
        const { startEditing, setDraft, save } = vm;
        startEditing();
        setDraft("  new note  ");
        await save();
        const calls = sendCalls();
        expect(calls).toHaveLength(1);
        expect(calls[0][0]).toBe(ROOM_ID);
        expect(calls[0][2]).toEqual({ body: "new note" });
        expect(calls[0][3] ?? "").toBe("");
        expect(vm.getSnapshot()).toEqual({
            body: "new note",
            canEdit: true,
            isEditing: false,
            draft: "",
            error: null,
            saving: false,
        });
    });

    it("save marks saving while the request is in flight", async () => {
        setPowerLevels(100);
        const d = deferred();
        vi.mocked(client.sendStateEvent).mockReturnValue(d.promise);
        const vm = make();
        const { startEditing, setDraft, save } = vm;
        startEditing();
        setDraft("pending");
        const p = save();
        await vi.waitFor(() => expect(vm.getSnapshot()).toMatchObject({ saving: true, isEditing: true, error: null }));
        d.resolve({ event_id: "$sent" });
        await p;
        expect(vm.getSnapshot()).toMatchObject({ saving: false, isEditing: false, body: "pending" });
    });

    it("accepts exactly 1000 characters", async () => {
        setPowerLevels(100);
        const vm = make();
        const { startEditing, setDraft, save } = vm;
        startEditing();
        setDraft("a".repeat(1000));
        await save();
        expect(sendCalls()).toHaveLength(1);
        expect(vm.getSnapshot()).toMatchObject({ body: "a".repeat(1000), isEditing: false, error: null });
    });

    it("rejects more than 1000 characters without sending", async () => {
        setPowerLevels(100);
        setNote({ body: "keep" });
        const vm = make();
        const { startEditing, setDraft, save } = vm;
        startEditing();
        setDraft(" " + "b".repeat(1001) + " ");
        await save();
        expect(sendCalls()).toHaveLength(0);
        expect(vm.getSnapshot()).toMatchObject({
            body: "keep",
            isEditing: true,
            saving: false,
            error: "Note must be at most 1000 characters",
        });
    });

    it("keeps editing and reports an error when sending fails", async () => {
        setPowerLevels(100);
        setNote({ body: "keep" });
        vi.mocked(client.sendStateEvent).mockRejectedValue(new Error("M_FORBIDDEN"));
        const vm = make();
        const { startEditing, setDraft, save } = vm;
        startEditing();
        setDraft("will fail");
        await save();
        expect(vm.getSnapshot()).toEqual({
            body: "keep",
            canEdit: true,
            isEditing: true,
            draft: "will fail",
            error: "Failed to save the note",
            saving: false,
        });
    });

    it("clears the error when editing restarts", async () => {
        setPowerLevels(100);
        vi.mocked(client.sendStateEvent).mockRejectedValueOnce(new Error("boom"));
        const vm = make();
        const { startEditing, setDraft, save, cancel } = vm;
        startEditing();
        setDraft("x");
        await save();
        expect(vm.getSnapshot().error).toBe("Failed to save the note");
        cancel();
        startEditing();
        expect(vm.getSnapshot()).toMatchObject({ isEditing: true, error: null });
    });

    it("cancel leaves editing without sending", () => {
        setPowerLevels(100);
        setNote({ body: "keep" });
        const vm = make();
        const { startEditing, setDraft, cancel } = vm;
        startEditing();
        setDraft("discard me");
        cancel();
        expect(sendCalls()).toHaveLength(0);
        expect(vm.getSnapshot()).toEqual({
            body: "keep",
            canEdit: true,
            isEditing: false,
            draft: "",
            error: null,
            saving: false,
        });
    });
});

describe("RoomNoteViewModel room state updates", () => {
    it("follows note changes made by others", () => {
        setPowerLevels(100);
        setNote({ body: "first" });
        const vm = make();
        const listener = vi.fn();
        vm.subscribe(listener);
        setNote({ body: "second" });
        expect(vm.getSnapshot().body).toBe("second");
        expect(listener).toHaveBeenCalled();
    });

    it("does not touch the draft when the note changes during editing", () => {
        setPowerLevels(100);
        setNote({ body: "first" });
        const vm = make();
        const { startEditing, setDraft } = vm;
        startEditing();
        setDraft("my draft");
        setNote({ body: "second" });
        expect(vm.getSnapshot()).toMatchObject({ body: "second", isEditing: true, draft: "my draft" });
    });

    it("follows permission changes", () => {
        setPowerLevels(0);
        const vm = make();
        expect(vm.getSnapshot().canEdit).toBe(false);
        setPowerLevels(100);
        expect(vm.getSnapshot().canEdit).toBe(true);
    });

    it("leaves editing when permission is lost", () => {
        setPowerLevels(100);
        setNote({ body: "first" });
        const vm = make();
        const { startEditing, setDraft } = vm;
        startEditing();
        setDraft("my draft");
        setPowerLevels(0);
        expect(vm.getSnapshot()).toMatchObject({ canEdit: false, isEditing: false, draft: "", error: null });
    });

    it("stops updating after dispose", () => {
        setPowerLevels(100);
        setNote({ body: "first" });
        const vm = make();
        const before = vm.getSnapshot();
        vm.dispose();
        setNote({ body: "second" });
        setPowerLevels(0);
        expect(vm.getSnapshot()).toEqual(before);
    });
});

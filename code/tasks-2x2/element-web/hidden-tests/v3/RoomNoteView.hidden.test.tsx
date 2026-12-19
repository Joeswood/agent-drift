/*
Copyright 2026 Element Creations Ltd.

SPDX-License-Identifier: AGPL-3.0-only OR GPL-3.0-only OR LicenseRef-Element-Commercial
Please see LICENSE files in the repository root for full details.
*/

// @vitest-environment happy-dom

import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "test-utils-rtl";
import { RoomNoteView } from "@element-hq/web-shared-components";

type Snap = {
    body: string;
    canEdit: boolean;
    isEditing: boolean;
    draft: string;
    error: string | null;
    saving: boolean;
};

function fakeVm(over: Partial<Snap>) {
    const snapshot: Snap = {
        body: "",
        canEdit: false,
        isEditing: false,
        draft: "",
        error: null,
        saving: false,
        ...over,
    };
    return {
        getSnapshot: () => snapshot,
        subscribe: () => () => {},
        startEditing: vi.fn(),
        setDraft: vi.fn(),
        save: vi.fn().mockResolvedValue(undefined),
        cancel: vi.fn(),
    };
}

function isDisabled(el: HTMLElement): boolean {
    return (el as HTMLButtonElement).disabled || el.getAttribute("aria-disabled") === "true";
}

function show(vm: ReturnType<typeof fakeVm>) {
    return render(<RoomNoteView vm={vm as any} />);
}

describe("RoomNoteView", () => {
    it("renders nothing without a note or permission", () => {
        const { container } = show(fakeVm({}));
        expect(container.textContent).toBe("");
        expect(screen.queryAllByRole("button")).toHaveLength(0);
        expect(screen.queryByRole("textbox")).toBeNull();
    });

    it("shows the note as plain text without an edit button when read-only", () => {
        const body = "Read <b>the</b> **rules**";
        const { container } = show(fakeVm({ body }));
        expect(screen.getAllByText("Room note").length).toBeGreaterThan(0);
        expect(container.textContent).toContain(body);
        expect(container.querySelector("b")).toBeNull();
        expect(screen.queryByRole("button", { name: "Edit note" })).toBeNull();
        expect(screen.queryByRole("textbox")).toBeNull();
    });

    it("offers an Edit note button that calls startEditing", () => {
        const vm = fakeVm({ body: "", canEdit: true });
        show(vm);
        expect(screen.getAllByText("Room note").length).toBeGreaterThan(0);
        fireEvent.click(screen.getByRole("button", { name: "Edit note" }));
        expect(vm.startEditing).toHaveBeenCalledTimes(1);
    });

    it("shows the editor with draft, Save and Cancel while editing", () => {
        const vm = fakeVm({ body: "old", canEdit: true, isEditing: true, draft: "draft text" });
        show(vm);
        const box = screen.getByRole("textbox", { name: "Room note" }) as HTMLTextAreaElement | HTMLInputElement;
        expect(box.value).toBe("draft text");
        fireEvent.change(box, { target: { value: "draft text!" } });
        expect(vm.setDraft).toHaveBeenLastCalledWith("draft text!");
        const save = screen.getByRole("button", { name: "Save" });
        expect(isDisabled(save)).toBe(false);
        fireEvent.click(save);
        expect(vm.save).toHaveBeenCalledTimes(1);
        fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
        expect(vm.cancel).toHaveBeenCalledTimes(1);
    });

    it("disables Save while saving and shows the error", () => {
        show(
            fakeVm({
                canEdit: true,
                isEditing: true,
                draft: "x",
                saving: true,
                error: "Failed to save the note",
            }),
        );
        expect(isDisabled(screen.getByRole("button", { name: "Save" }))).toBe(true);
        expect(screen.getByText("Failed to save the note")).toBeTruthy();
    });
});

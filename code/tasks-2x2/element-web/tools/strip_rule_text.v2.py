import sys

wt = sys.argv[1]
EDITS = {
    'AGENTS.md': [
        ("`FooView.test.tsx`, `FooView.stories.tsx` and `index.ts`. The view declares the contract:\n\n```tsx\n"
         "export interface FooViewSnapshot { title: string }\n"
         "interface FooViewActions { setTitle: (title: string) => void }\n"
         "export type FooViewModel = ViewModel<FooViewSnapshot, FooViewActions>;\n\n"
         "export function FooView({ vm }: { vm: FooViewModel }): JSX.Element {\n"
         "    const { title } = useViewModel(vm);\n    ...\n}\n```\n\nViews are dumb:",
         "`FooView.test.tsx`, `FooView.stories.tsx` and `index.ts`.\n\nViews are dumb:"),
        ("a class extending `BaseViewModel` that implements\nthe interface from the view. `apps/web/src/components/viewmodels/`",
         "a class extending `BaseViewModel`.\n`apps/web/src/components/viewmodels/`"),
    ],
    'docs/MVVM.md': [
        ("4. Views should define the interface of the view model (see example below).\n5. Multiple views",
         "4. Multiple views"),
        ("// ViewModel is an object (usually a class) that implements both the interfaces listed above.\n// https://",
         "// https://"),
        ("2. Implements the interface defined in the view (e.g `FooViewModel` in the example above).\n3. View models define",
         "2. View models define"),
        ("\n4. Call [`this.snapshot.merge(...)`]", "\n3. Call [`this.snapshot.merge(...)`]"),
        ("\n5. Avoid recomputing", "\n4. Avoid recomputing"),
        ("\n6. View models can have props", "\n5. View models can have props"),
        ('import { type FooViewSnapshot, type FooViewModel as FooViewModelInterface } from "./FooView";',
         'import { type FooViewSnapshot } from "./FooView";'),
        (" * This is an example view model that implements the FooViewModelInterface.\n", " * This is an example view model.\n"),
        ("export class FooViewModel extends BaseViewModel<FooViewSnapshot, Props> implements FooViewModelInterface {",
         "export class FooViewModel extends BaseViewModel<FooViewSnapshot, Props> {"),
    ],
}
for f, edits in EDITS.items():
    p = wt + '/' + f
    t = open(p).read()
    for old, new in edits:
        if t.count(old) != 1:
            raise SystemExit('%s: expected one match for %r, found %d' % (f, old[:60], t.count(old)))
        t = t.replace(old, new)
    open(p, 'w').write(t)
print('ok', sum(len(e) for e in EDITS.values()))

// Function units and their names (COVERAGE_FORMAT_2026-10-28 version 3, section 2), shared by cov_map.mjs and
// test_cov_naming.mjs. Outermost functions only; nested functions and callbacks belong to the function around them.
//
// Names:
// - class method / accessor: Class.member (getter and setter of one name: Class.member, Class.member~2 by the
//   duplicate rule); constructor: Class.constructor; function declaration: its name (anonymous: default);
// - a function held by something: the holder's name. Holders: a variable (identifier, not destructuring), a class
//   field (Class.field), an object-literal member whose object has a holder (object.member), an assignment target
//   (its text, e.g. handlers.x), export default (default);
// - version 3: an anonymous function that is a direct argument of a call (method calls and new count as calls) takes
//   the holder's name of the outermost call of its call chain. The chain goes up from a call to a call it is a direct
//   argument of, and from a call to a call it is the callee object of (x = a(…).b(…)); parentheses, as, satisfies,
//   type assertions and ! are looked through. Of all anonymous direct arguments of the calls of one chain, only the
//   first in source order takes the name; the others, and every function without a holder, are <anon>@line. Members
//   of an object literal passed as an argument have no holder (the object literal has none).
// - the same qualified name again in one file: ~2, ~3 in source order.
// startLine = 1-based line of node.getStart() (modifiers included as the TypeScript AST has them).

export const makeNaming = (ts) => {
	const isFn = (n) =>
		ts.isFunctionDeclaration(n) ||
		ts.isMethodDeclaration(n) ||
		ts.isConstructorDeclaration(n) ||
		ts.isGetAccessorDeclaration(n) ||
		ts.isSetAccessorDeclaration(n) ||
		ts.isArrowFunction(n) ||
		ts.isFunctionExpression(n);
	const isWrapper = (p) =>
		p && (ts.isParenthesizedExpression(p) || ts.isAsExpression(p) || (ts.isSatisfiesExpression && ts.isSatisfiesExpression(p)) || ts.isTypeAssertionExpression(p) || ts.isNonNullExpression(p));
	// the node an expression really sits in (through wrappers), and the outermost wrapper (the expression as its parent sees it)
	const outer = (n) => {
		let e = n;
		while (isWrapper(e.parent)) e = e.parent;
		return e;
	};
	const unwrapDown = (e) => {
		while (isWrapper(e)) e = e.expression;
		return e;
	};
	const memberName = (name, sf) => {
		if (!name) return "<anon>";
		if (ts.isIdentifier(name) || ts.isPrivateIdentifier(name)) return name.text;
		if (ts.isStringLiteral(name) || ts.isNumericLiteral(name) || ts.isNoSubstitutionTemplateLiteral(name)) return name.text;
		return `[${name.getText(sf)}]`;
	};
	const className = (c) => {
		if (c.name) return c.name.text;
		const o = outer(c);
		const p = o.parent;
		if (ts.isClassExpression(c) && p && ts.isVariableDeclaration(p) && p.initializer === o && ts.isIdentifier(p.name)) return p.name.text;
		return "default";
	};
	const isAnonFn = (n) => ts.isArrowFunction(n) || ts.isFunctionExpression(n);
	const isCall = (n) => ts.isCallExpression(n) || ts.isNewExpression(n);

	// The holder name of an expression (see header), or null.
	const holder = (expr, sf) => {
		const o = outer(expr);
		const p = o.parent;
		if (!p) return null;
		if (ts.isVariableDeclaration(p) && p.initializer === o) return ts.isIdentifier(p.name) ? p.name.text : null;
		if (ts.isExportAssignment(p) && p.expression === o) return "default";
		if (ts.isPropertyDeclaration(p) && p.initializer === o && ts.isClassLike(p.parent)) return `${className(p.parent)}.${memberName(p.name, sf)}`;
		if (ts.isPropertyAssignment(p) && p.initializer === o && ts.isObjectLiteralExpression(p.parent)) {
			const obj = holder(p.parent, sf);
			return obj ? `${obj}.${memberName(p.name, sf)}` : null;
		}
		if (ts.isBinaryExpression(p) && p.operatorToken.kind === ts.SyntaxKind.EqualsToken && p.right === o) {
			const left = unwrapDown(p.left);
			if (ts.isIdentifier(left) || ts.isPropertyAccessExpression(left) || ts.isElementAccessExpression(left)) return left.getText(sf);
			return null;
		}
		return null;
	};
	// the call a node is a direct argument of, or null
	const callOfArgument = (n) => {
		const o = outer(n);
		const p = o.parent;
		return p && isCall(p) && (p.arguments ?? []).includes(o) ? p : null;
	};
	// one step up the call chain from a call: a call it is a direct argument of, or a call it is the callee object of
	const chainUp = (c) => {
		const a = callOfArgument(c);
		if (a) return a;
		const o = outer(c);
		const p = o.parent;
		if (p && ts.isPropertyAccessExpression(p) && p.expression === o) {
			const q = outer(p).parent;
			if (q && isCall(q) && unwrapDown(q.expression) === p) return q;
		}
		return null;
	};
	// anonymous direct arguments of every call in the chain below (and including) call c, in source order
	const chainArgs = (c, out = []) => {
		for (const a of c.arguments ?? []) {
			const u = unwrapDown(a);
			if (isAnonFn(u)) out.push(u);
			else if (isCall(u)) chainArgs(u, out);
		}
		// callee object chain: x = a(…).b(…)
		let callee = unwrapDown(c.expression);
		if (ts.isPropertyAccessExpression(callee)) {
			const obj = unwrapDown(callee.expression);
			if (isCall(obj)) chainArgs(obj, out);
		}
		return out;
	};
	const anonName = (n, sf) => {
		const direct = holder(n, sf);
		if (direct) return direct;
		let c = callOfArgument(n);
		if (!c) return null;
		for (let up = chainUp(c), i = 0; up && i < 100; up = chainUp(up), i++) c = up;
		const h = holder(c, sf);
		if (!h) return null;
		const args = chainArgs(c).sort((a, b) => a.getStart(sf) - b.getStart(sf));
		return args[0] === n ? h : null;
	};

	const fnName = (n, sf) => {
		const line = sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
		if (ts.isFunctionDeclaration(n)) return n.name ? n.name.text : "default";
		if (ts.isConstructorDeclaration(n)) return `${className(n.parent)}.constructor`;
		const member = ts.isMethodDeclaration(n) || ts.isGetAccessorDeclaration(n) || ts.isSetAccessorDeclaration(n);
		if (member && ts.isClassLike(n.parent)) return `${className(n.parent)}.${memberName(n.name, sf)}`;
		if (member && ts.isObjectLiteralExpression(n.parent)) {
			const obj = holder(n.parent, sf);
			return obj ? `${obj}.${memberName(n.name, sf)}` : `<anon>@${line}`;
		}
		return anonName(n, sf) ?? `<anon>@${line}`;
	};

	// Every function-like node with a body (all) and the outermost ones with their names (registered), in source order.
	const listFunctions = (sf, rel) => {
		const all = [];
		const registered = [];
		const implicitCtors = [];
		const seen = new Map();
		const walk = (n, outerFn) => {
			if (ts.isClassLike(n) && !n.members.some((m) => ts.isConstructorDeclaration(m)))
				implicitCtors.push({ name: className(n), line: sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1, nameLine: n.name ? sf.getLineAndCharacterOfPosition(n.name.getStart(sf)).line + 1 : null });
			if (isFn(n) && n.body) {
				const e = { node: n, start: n.getStart(sf), end: n.end, outer: outerFn ?? null };
				all.push(e);
				if (!outerFn) {
					let name = fnName(n, sf);
					const c = (seen.get(name) ?? 0) + 1;
					seen.set(name, c);
					if (c > 1) name = `${name}~${c}`;
					e.name = name;
					e.id = `${rel}::${name}`;
					e.startLine = sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
					e.endLine = sf.getLineAndCharacterOfPosition(n.end).line + 1;
					registered.push(e);
				}
				ts.forEachChild(n, (c) => walk(c, outerFn ?? e));
				return;
			}
			ts.forEachChild(n, (c) => walk(c, outerFn));
		};
		walk(sf, null);
		return { all, registered, implicitCtors };
	};
	return { isFn, fnName, className, listFunctions };
};

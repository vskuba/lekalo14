"use strict";
// State: a context passes calls to the state it keeps in a field, and three or more
// state classes put the next member of the family into it.
const { lineOf, isCall, isMember, walk, keyName, propName } = require("../../js/signs_js.js");

class StateSign {
  constructor() {
    this.calls = new Map();
    this.setters = new Map();
    this.transitions = [];
  }

  read(signs, file) {
    const classes = signs.classes;
    const calls = this.calls;
    // a context calls a method on the object it keeps in a field
    for (const info of classes.values()) {
      if (info.file !== file) continue;
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        walk(body, call => {
          if (!isCall(call) || !isMember(call.callee) || call.callee.computed) return;
          const object = call.callee.object;
          if (!isMember(object) || object.computed || object.object.type !== "ThisExpression") return;
          const F = propName(object.property);
          const M = keyName(call.callee.property);
          if (!F || !M) return;
          const key = info.full + "|" + F + "|" + M;
          if (!calls.has(key)) calls.set(key, { C: info.full, F, M, file: info.file, line: lineOf(call) });
        });
      }
    }
    const setters = this.setters;
    // setters of the context: setState(state) { this.state = state; }
    for (const info of classes.values()) {
      if (info.file !== file) continue;
      const map = new Map();
      for (const method of info.methods.values()) {
        if (!method.node || method.noBody || !method.node.body) continue;
        const raw = method.node.params || [];
        if (raw.length !== 1) continue;
        let p = raw[0];
        if (p.type === "AssignmentPattern") p = p.left;
        if (p.type === "TSParameterProperty") p = p.parameter;
        if (p.type !== "Identifier") continue;
        walk(method.node.body, n => {
          if (n.type !== "AssignmentExpression" || n.operator !== "=") return;
          if (!isMember(n.left) || n.left.computed || n.left.object.type !== "ThisExpression") return;
          if (n.right.type !== "Identifier" || n.right.name !== p.name) return;
          const F = propName(n.left.property);
          if (F) map.set(method.name, F);
        });
      }
      if (map.size) setters.set(info.full, map);
    }
    const transition = (Sinfo, method, line, target, X, extra) => {
      if (!target || !X || !classes.has(X)) return null;
      return { S: Sinfo.full, M: method.name, line, X, target, ...extra };
    };
    const parseTarget = (object, Sinfo, params) => {
      if (object.type === "Identifier" && params.has(object.name))
        return { kind: "param", name: object.name, type: params.get(object.name) };
      if (isMember(object) && !object.computed && object.object.type === "ThisExpression") {
        const ctxField = propName(object.property);
        if (ctxField) return { kind: "thisField", field: ctxField, type: this.fieldTypeName(Sinfo, ctxField) };
      }
      return null;
    };
    for (const Sinfo of classes.values()) {
      if (Sinfo.file !== file) continue;
      for (const method of Sinfo.methods.values()) {
        if (!method.node || method.noBody) continue;
        const body = method.node.body;
        if (!body) continue;
        const params = new Map();
        for (const raw of method.node.params || []) {
          let p = raw;
          if (p.type === "AssignmentPattern") p = p.left;
          if (p.type === "TSParameterProperty") p = p.parameter;
          if (p.type === "Identifier") params.set(p.name, signs.typeOf(p.typeAnnotation, Sinfo.file).name);
        }
        const made = new Map();
        walk(body, n => {
          if (n.type === "VariableDeclarator" && n.id.type === "Identifier" && n.init && n.init.type === "NewExpression") {
            const name = signs.newType(n.init, Sinfo.file);
            if (name) made.set(n.id.name, name);
          }
        });
        const classOf = node => {
          if (!node) return null;
          if (node.type === "NewExpression") return signs.newType(node, Sinfo.file);
          if (node.type === "Identifier" && made.has(node.name)) return made.get(node.name);
          return null;
        };
        walk(body, n => {
          if (n.type === "AssignmentExpression" && n.operator === "=" && isMember(n.left) && !n.left.computed) {
            const F = propName(n.left.property);
            const target = parseTarget(n.left.object, Sinfo, params);
            const X = classOf(n.right);
            if (F && target && X) {
              const one = transition(Sinfo, method, lineOf(n), target, X, { F, setter: null });
              if (one) this.transitions.push(one);
            }
          } else if (isCall(n) && isMember(n.callee) && !n.callee.computed && n.arguments.length) {
            const setterName = keyName(n.callee.property);
            const target = parseTarget(n.callee.object, Sinfo, params);
            const X = classOf(n.arguments[0]);
            if (setterName && target && X) {
              const one = transition(Sinfo, method, lineOf(n), target, X, { F: null, setter: setterName });
              if (one) this.transitions.push(one);
            }
          }
        });
      }
    }
  }

  join(signs) {
    const classes = signs.classes;
    const calls = this.calls;
    const setters = this.setters;
    const resolved = [];
    for (const tr of this.transitions) {
      const targetType = tr.target.type;
      let candidates = [];
      if (tr.setter) {
        for (const entry of calls.values()) {
          if (entry.M !== tr.M) continue;
          const F = setters.get(entry.C)?.get(tr.setter);
          if (F !== entry.F) continue;
          if (targetType && entry.C !== targetType) continue;
          candidates.push(entry);
        }
      } else {
        for (const entry of calls.values()) {
          if (entry.F !== tr.F || entry.M !== tr.M) continue;
          if (targetType && entry.C !== targetType) continue;
          candidates.push(entry);
        }
      }
      const compatible = entry => {
        const info = classes.get(entry.C);
        if (!info) return false;
        if (!tr.setter && !(info.fields.has(entry.F) || info.given.has(entry.F) || info.set.has(entry.F) || info.late.has(entry.F) || info.created.has(entry.F)))
          return false;
        const T = this.fieldTypeName(info, entry.F);
        if (!T) return true;
        const holds = name => T === name || signs.above(name).includes(T);
        return holds(tr.S) && holds(tr.X);
      };
      candidates = candidates.filter(compatible);
      if (candidates.length > 1) {
        const depth = entry => {
          const T = this.fieldTypeName(classes.get(entry.C), entry.F);
          return T ? signs.above(T).length : -1;
        };
        const best = Math.max(...candidates.map(depth));
        const top = candidates.filter(entry => depth(entry) === best);
        if (top.length === 1) candidates = top;
        else candidates = [];
      }
      if (candidates.length !== 1) continue;
      const entry = candidates[0];
      resolved.push({ ...tr, C: entry.C, F: tr.setter ? setters.get(entry.C).get(tr.setter) : tr.F, contextLine: entry.line, contextFile: entry.file });
    }
    const groups = new Map();
    for (const tr of resolved) {
      const key = tr.C + "|" + tr.F + "|" + tr.M;
      if (!groups.has(key)) groups.set(key, { C: tr.C, F: tr.F, M: tr.M, file: tr.contextFile, line: tr.contextLine, transitions: [] });
      groups.get(key).transitions.push(tr);
    }
    const found = new Map();
    for (const group of groups.values()) {
      const info = classes.get(group.C);
      const T = this.fieldTypeName(info, group.F);
      let P = T ? this.parentFromType(signs, T, group.M) : null;
      if (!P) {
        let common = null;
        for (const tr of group.transitions) {
          const parents = [tr.S, ...signs.above(tr.S)].filter(parent =>
            signs.methodsOfType(parent).has(group.M) && signs.below(parent).length >= 3 &&
            (tr.X === parent || signs.below(parent).includes(tr.X)));
          common = common === null ? new Set(parents) : new Set([...common].filter(one => parents.includes(one)));
        }
        if (!common || !common.size) continue;
        P = [...common].sort((a, b) => signs.above(b).length - signs.above(a).length)[0];
      }
      if (!P || !signs.methodsOfType(P).has(group.M) || signs.below(P).length < 3) continue;
      const states = new Set();
      for (const tr of group.transitions) {
        if (tr.S !== P && !signs.below(P).includes(tr.S)) continue;
        if (tr.X !== P && !signs.below(P).includes(tr.X)) continue;
        states.add(tr.S);
      }
      if (states.size < 3) continue;
      if (!found.has(P)) found.set(P, { file: group.file, line: group.line, owner: classes.get(group.C)?.record, parts: new Set() });
      for (const one of states) found.get(P).parts.add(one);
    }
    for (const [P, one] of found) signs.addGroup(one.owner, "state", P, one.file, one.line, [...one.parts]);
  }

  fieldTypeName(info, field) {
    if (!info || !field) return null;
    const declared = info.fields.get(field);
    if (declared && declared.type && declared.type.name) return declared.type.name;
    for (const map of [info.given, info.set, info.late]) {
      const entry = map.get(field);
      if (entry && entry.type && entry.type.name) return entry.type.name;
    }
    return info.created.get(field) || null;
  }

  parentFromType(signs, typeName, method) {
    if (!typeName) return null;
    for (const one of [typeName, ...signs.above(typeName)])
      if (signs.methodsOfType(one).has(method) && signs.below(one).length >= 3) return one;
    return null;
  }
}

module.exports = StateSign;

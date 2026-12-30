"use strict";
// Data Transfer Object: classes that only carry data over a border and hold no work. The proof is the use
// or mark of a framework, never the name: class-validator or class-transformer marks on their fields, or
// a type of a NestJS @Body() in a controller. Three or more, one find.
const { lineOf, isCall, isFunction } = require("../../js/signs_js.js");

const MARK_SOURCES = new Set(["class-validator", "class-transformer"]);
const FIELD_TYPES = new Set(["ClassProperty", "ClassPrivateProperty", "ClassAccessorProperty"]);

class DataTransferObjectSign {
  constructor() {
    this.marked = new Map(); // full => {file, line, proof} of a class with framework marks on its fields
    this.used = new Set(); // full names of classes used as a @Body() type, checked in join
  }

  read(signs, file) {
    for (const info of signs.classes.values()) {
      if (info.file !== file) continue;
      const proof = this.markedBy(signs, info, file);
      if (proof && this.carries(info)) this.marked.set(info.full, { file, line: lineOf(info.node), proof });
      this.readBodies(signs, info, file);
    }
  }

  /** The source of a framework mark on a field of the class, or null. */
  markedBy(signs, info, file) {
    for (const member of info.node.body.body) {
      if (!FIELD_TYPES.has(member.type)) continue;
      for (const d of member.decorators || []) {
        const mark = signs.decoratorImport(d, file);
        if (mark && MARK_SOURCES.has(mark.source)) return mark.source;
      }
    }
    return null;
  }

  /** A class that only carries data: fields are there, and no method but the constructor holds work. */
  carries(info) {
    let fields = false;
    for (const member of info.node.body.body) {
      if (FIELD_TYPES.has(member.type)) {
        fields = true;
        if (isFunction(member.value)) return false;
      } else if (member.type === "ClassMethod" || member.type === "ClassPrivateMethod") {
        if (member.kind !== "constructor") return false;
      } else if (member.type === "TSDeclareMethod") return false;
    }
    return fields;
  }

  /** The types of @Body() parameters in a @Controller class. */
  readBodies(signs, info, file) {
    const controller = (info.node.decorators || []).some(d => {
      const mark = signs.decoratorImport(d, file);
      return mark && mark.source === "@nestjs/common" && mark.name === "Controller";
    });
    if (!controller) return;
    for (const entry of info.methods.values()) {
      if (!entry.node || !entry.node.params) continue;
      for (const raw of entry.node.params) {
        let param = raw;
        if (param.type === "TSParameterProperty") param = param.parameter;
        if (param.type === "AssignmentPattern") param = param.left;
        if (param.type !== "Identifier") continue;
        const body = (param.decorators || []).some(d => {
          const mark = signs.decoratorImport(d, file);
          return mark && mark.source === "@nestjs/common" && mark.name === "Body";
        });
        if (!body || !param.typeAnnotation) continue;
        const annotation = param.typeAnnotation.typeAnnotation;
        if (annotation && annotation.type === "TSTypeReference") {
          const target = signs.resolveName(annotation.typeName, file);
          if (target) this.used.add(target);
        }
      }
    }
  }

  /** A class with a parent that works, or with one nobody can read, is more than data. */
  parentsCarry(signs, info) {
    const seen = new Set([info]);
    for (let one = info; one.node.superClass && !isCall(one.node.superClass); seen.add(one)) {
      one = signs.classes.get(one.ext[0]);
      if (!one || seen.has(one) || !this.carries(one)) return false;
    }
    return true;
  }

  join(signs) {
    const carriers = new Map([...this.marked].filter(([full]) => this.parentsCarry(signs, signs.classes.get(full)))); // full => {file, line, proof}
    for (const full of this.used) {
      if (carriers.has(full)) continue;
      const info = signs.classes.get(full);
      if (info && this.carries(info) && this.parentsCarry(signs, info)) carriers.set(full, { file: info.file, line: lineOf(info.node), proof: "nestjs" });
    }
    if (carriers.size < 3) return;
    const proofs = new Set([...carriers.values()].map(one => one.proof));
    const name = proofs.size === 1 ? [...proofs][0] : "dto";
    const first = [...carriers.entries()].map(([part, one]) => ({ part, ...one }))
      .sort((a, b) => a.file < b.file ? -1 : a.file > b.file ? 1 : a.line - b.line)[0];
    const owner = signs.ownerOf(first.file);
    if (owner) signs.addGroup(owner, "data_transfer_object", name, first.file, first.line, [...carriers.keys()]);
  }
}

module.exports = DataTransferObjectSign;

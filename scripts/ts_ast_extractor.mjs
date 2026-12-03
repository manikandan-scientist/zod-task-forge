#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

/**
 * TypeScript AST / Symbol Extractor for ZOD TASKFORGE AI.
 * Prefers the TypeScript Compiler API (ts.createSourceFile) from the target
 * repository's node_modules/typescript when present, and falls back to
 * lexical/structural TypeScript declaration parsing without inventing symbols.
 */

function loadTypeScriptCompiler(repoDir) {
  const candidates = [
    path.join(repoDir, "node_modules", "typescript", "lib", "typescript.js"),
    path.join(process.cwd(), "node_modules", "typescript", "lib", "typescript.js"),
  ];
  const req = createRequire(import.meta.url);
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      try {
        const mod = req(candidate);
        if (mod && typeof mod.createSourceFile === "function") {
          return mod;
        }
      } catch {
        // try next
      }
    }
  }
  return null;
}

function walkFiles(dir, results = []) {
  if (!fs.existsSync(dir)) return results;
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    if (
      entry.name === "node_modules" ||
      entry.name === ".git" ||
      entry.name === "dist" ||
      entry.name === "build" ||
      entry.name === ".turbo" ||
      entry.name === "coverage"
    ) {
      continue;
    }
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walkFiles(fullPath, results);
    } else if (
      entry.isFile() &&
      /\.(ts|tsx|mts|cts)$/.test(entry.name) &&
      !entry.name.endsWith(".d.ts")
    ) {
      results.push(fullPath);
    }
  }
  return results;
}

function classifyVariableKind(name, initializerText) {
  const text = (initializerText || "").trim();
  if (
    /^(z\.|zod\.|_?zod|create|make|schema|Zod)/i.test(text) ||
    /Schema$/i.test(name)
  ) {
    return "schema";
  }
  if (/^(\(|async\s*\(|function\b)/.test(text) || /=>/.test(text.split("\n")[0] || "")) {
    return "function";
  }
  return "const";
}

function extractWithTsCompiler(ts, filePath, content) {
  const sourceFile = ts.createSourceFile(
    filePath,
    content,
    ts.ScriptTarget.Latest,
    true
  );
  const exports = [];
  const imports = [];

  function hasExportModifier(node) {
    const mods = ts.canHaveModifiers(node) ? ts.getModifiers(node) : undefined;
    return Boolean(mods && mods.some((m) => m.kind === ts.SyntaxKind.ExportKeyword));
  }

  function getLine(pos) {
    return sourceFile.getLineAndCharacterOfPosition(pos).line + 1;
  }

  function firstLine(node) {
    return node.getText(sourceFile).split("\n")[0].trim().slice(0, 180);
  }

  ts.forEachChild(sourceFile, (node) => {
    if (ts.isImportDeclaration(node) && ts.isStringLiteral(node.moduleSpecifier)) {
      imports.push(node.moduleSpecifier.text);
      return;
    }

    if (ts.isExportDeclaration(node)) {
      const line = getLine(node.getStart(sourceFile));
      const fromModule =
        node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)
          ? node.moduleSpecifier.text
          : null;
      if (node.exportClause && ts.isNamedExports(node.exportClause)) {
        for (const spec of node.exportClause.elements) {
          exports.push({
            name: spec.name.text,
            kind: fromModule ? "re-export" : "export",
            line,
            signature: firstLine(node),
          });
        }
      } else if (fromModule) {
        exports.push({
          name: `* from ${fromModule}`,
          kind: "re-export",
          line,
          signature: firstLine(node),
        });
      }
      return;
    }

    if (!hasExportModifier(node)) return;
    const line = getLine(node.getStart(sourceFile));

    if (ts.isFunctionDeclaration(node) && node.name) {
      exports.push({
        name: node.name.text,
        kind: "function",
        line,
        signature: firstLine(node),
      });
    } else if (ts.isClassDeclaration(node) && node.name) {
      exports.push({
        name: node.name.text,
        kind: "class",
        line,
        signature: firstLine(node),
      });
    } else if (ts.isInterfaceDeclaration(node)) {
      exports.push({
        name: node.name.text,
        kind: "interface",
        line,
        signature: firstLine(node),
      });
    } else if (ts.isTypeAliasDeclaration(node)) {
      exports.push({
        name: node.name.text,
        kind: "type",
        line,
        signature: firstLine(node),
      });
    } else if (ts.isEnumDeclaration(node)) {
      exports.push({
        name: node.name.text,
        kind: "enum",
        line,
        signature: firstLine(node),
      });
    } else if (ts.isVariableStatement(node)) {
      for (const decl of node.declarationList.declarations) {
        if (ts.isIdentifier(decl.name)) {
          const initText = decl.initializer ? decl.initializer.getText(sourceFile) : "";
          exports.push({
            name: decl.name.text,
            kind: classifyVariableKind(decl.name.text, initText),
            line,
            signature: firstLine(node),
          });
        }
      }
    }
  });

  return { parser: "typescript-ast", exports, imports };
}

function extractWithStructuralFallback(content) {
  const exports = [];
  const imports = [];
  const lines = content.split(/\r?\n/);

  const importRegex = /^\s*import\s+.*?\s+from\s+["']([^"']+)["']/;
  const declRegex =
    /^\s*export\s+(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?(function\*?|class|interface|type|enum|const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)/;
  const namedExportRegex = /^\s*export\s*\{([^}]+)\}(?:\s*from\s*["']([^"']+)["'])?/;
  const starExportRegex = /^\s*export\s*\*\s*(?:as\s+([A-Za-z_$][A-Za-z0-9_$]*)\s+)?from\s*["']([^"']+)["']/;

  for (let i = 0; i < lines.length; i++) {
    const lineText = lines[i];
    const lineNum = i + 1;

    const imp = lineText.match(importRegex);
    if (imp) {
      imports.push(imp[1]);
      continue;
    }

    const decl = lineText.match(declRegex);
    if (decl) {
      let kind = decl[1].replace("*", "");
      const name = decl[2];
      if (kind === "const" || kind === "let" || kind === "var") {
        const rhs = lineText.split("=").slice(1).join("=").trim();
        kind = classifyVariableKind(name, rhs);
      }
      exports.push({
        name,
        kind,
        line: lineNum,
        signature: lineText.trim().slice(0, 180),
      });
      continue;
    }

    const named = lineText.match(namedExportRegex);
    if (named) {
      const fromMod = named[2] || null;
      const items = named[1]
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      for (const item of items) {
        const cleaned = item.replace(/^type\s+/, "");
        const parts = cleaned.split(/\s+as\s+/);
        const exportedName = (parts[1] || parts[0]).trim();
        if (exportedName) {
          exports.push({
            name: exportedName,
            kind: fromMod ? "re-export" : "export",
            line: lineNum,
            signature: lineText.trim().slice(0, 180),
          });
        }
      }
      continue;
    }

    const star = lineText.match(starExportRegex);
    if (star) {
      exports.push({
        name: star[1] || `* from ${star[2]}`,
        kind: "re-export",
        line: lineNum,
        signature: lineText.trim().slice(0, 180),
      });
    }
  }

  return { parser: "structural-ts-scanner", exports, imports };
}

function main() {
  const repoDir = process.argv[2];
  if (!repoDir || !fs.existsSync(repoDir)) {
    console.error(JSON.stringify({ error: "Repository path does not exist." }));
    process.exit(1);
  }

  const ts = loadTypeScriptCompiler(repoDir);
  const files = walkFiles(repoDir);
  const parsedFiles = [];

  for (const absPath of files) {
    const relPath = path.relative(repoDir, absPath).split(path.sep).join("/");
    const content = fs.readFileSync(absPath, "utf8");
    const lineCount = content.split(/\r?\n/).length;
    const isTest =
      /(^|\/)(__tests__|tests?|test)\//.test(relPath) ||
      /\.(test|spec)\.(ts|tsx|mts|cts)$/.test(relPath);

    const parsed = ts
      ? extractWithTsCompiler(ts, absPath, content)
      : extractWithStructuralFallback(content);

    parsedFiles.push({
      path: relPath,
      lines: lineCount,
      bytes: Buffer.byteLength(content, "utf8"),
      is_test: isTest,
      parser: parsed.parser,
      exports: parsed.exports,
      imports: parsed.imports,
    });
  }

  process.stdout.write(
    JSON.stringify({
      ts_compiler_available: Boolean(ts),
      ts_version: ts ? ts.version : null,
      total_ts_files: parsedFiles.length,
      files: parsedFiles,
    })
  );
}

main();

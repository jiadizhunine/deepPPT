"use strict";

const path = require("path");
const { createRequire } = require("module");

const ALLOWED_TYPES = new Set(["jpg", "png", "svg"]);

function candidateRequires() {
  const candidates = [require];
  const script = process.env.DEEPPPT_NODE_SCRIPT;
  if (script) candidates.push(createRequire(path.resolve(script)));
  return candidates;
}

function loadImageSize() {
  for (const projectRequire of candidateRequires()) {
    try {
      return projectRequire("image-size");
    } catch (error) {
      if (error && error.code !== "MODULE_NOT_FOUND") throw error;
    }

    try {
      const pptxgenEntry = projectRequire.resolve("pptxgenjs");
      return createRequire(pptxgenEntry)("image-size");
    } catch (error) {
      if (error && error.code !== "MODULE_NOT_FOUND") throw error;
    }
  }
  throw new Error(
    "deepPPT image policy could not resolve image-size. Install the pinned " +
      "PptxGenJS dependencies before running the builder."
  );
}

const imageSize = loadImageSize();
if (!Array.isArray(imageSize.types) || typeof imageSize.disableTypes !== "function") {
  throw new Error("deepPPT image policy is incompatible with the installed image-size API.");
}

imageSize.disableTypes(imageSize.types.filter((type) => !ALLOWED_TYPES.has(type)));

import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import reactHooks from "eslint-plugin-react-hooks";
import { defineConfig, globalIgnores } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";
import { gateConfig } from "./lint/gate.js";

export default defineConfig(
  globalIgnores(["dist", "coverage", "src/api/schema.ts", "lint/fixtures"]),
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  tseslint.configs.stylisticTypeChecked,
  reactHooks.configs.flat.recommended,
  {
    languageOptions: {
      globals: globals.browser,
      parserOptions: {
        projectService: {
          allowDefaultProject: ["eslint.config.js"],
        },
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },
  // The raw-value gate: no colour literal, arbitrary value or unknown class (lint/gate.js).
  // It covers every .ts and .tsx file, shadcn's copied components included.
  gateConfig,
  // Formatting is Prettier's; turn off every rule that would fight it.
  prettier,
);

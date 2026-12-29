import { registerHooks } from "node:module";

// Lets unit tests load modules that import each other through "@/", as the app does.
registerHooks({
  resolve(specifier, context, next) {
    return specifier.startsWith("@/")
      ? next(new URL(`../src/${specifier.slice(2)}.ts`, import.meta.url).href, context)
      : next(specifier, context);
  },
});

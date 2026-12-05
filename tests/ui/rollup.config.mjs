import commonjs from "@rollup/plugin-commonjs";
import resolve from "@rollup/plugin-node-resolve";
import replace from "@rollup/plugin-replace";

export default {
  input: "tests/ui/runtime.js",
  output: { file: "tests/ui/.build/runtime.js", format: "iife" },
  plugins: [
    replace({ preventAssignment: true, "process.env.NODE_ENV": JSON.stringify("development") }),
    resolve({ browser: true }),
    commonjs(),
  ],
};

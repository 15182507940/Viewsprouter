// IE11 全流程补丁入口：语法级补丁 + DOM 补丁，必须在 motion.js / app.js 之前加载。
import "core-js/stable";
import "regenerator-runtime/runtime";
import "whatwg-fetch";
import "./shims.js";

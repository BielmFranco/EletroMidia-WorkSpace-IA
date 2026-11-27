import { mount } from "svelte";

import "./estilo/fonte.css";
import "./estilo/base.css";
// Antes do App: o tema salvo é aplicado no <html> antes do primeiro desenho.
import "./lib/preferencias.svelte.js";
import App from "./App.svelte";

export default mount(App, { target: document.getElementById("app") });

// Pruebas de carreras as?ncronas sin cámara ni dependencias externas.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const source = fs.readFileSync(__dirname + "/deteccion.js", "utf8");

function entorno({ api, ubicacion = {port:"5000"}, temporizadores = {setTimeout, clearTimeout} } = {}) {
    const elementos = new Map();
    const elemento = selector => {
        if (!elementos.has(selector)) elementos.set(selector, {
            textContent:"", dataset:{}, hidden:false, srcObject:{}, readyState:2,
            videoWidth:640, videoHeight:480, replaceChildren(){},
            setAttribute(){}, append(){}, scrollIntoView(){}
        });
        return elementos.get(selector);
    };
    const peticiones = [];
    const contexto = vm.createContext({
        location:ubicacion, AbortController, FormData, Blob, TypeError,
        ...temporizadores,
        document:{
            querySelector:selector => selector.startsWith("meta") ? {content:api} : elemento(selector),
            getElementById:elemento,
            createElement:() => ({
                getContext:() => ({drawImage(){}}),
                toBlob:callback => callback(new Blob(["frame"]))
            }),
            createElementNS:() => ({setAttribute(){}})
        },
        fetch:(url, opciones) => new Promise((resolve, reject) => {
            peticiones.push({url, opciones, resolve, reject});
            opciones.signal.addEventListener("abort", () => reject(opciones.signal.reason));
        }),
        cambiarCamara(){}, seleccionarDanza(){}, mostrarErrorDispositivo(){},
        apagarCamara:() => vm.runInContext("detenerDeteccion()", contexto)
    });
    vm.runInContext(source, contexto);
    return {contexto, peticiones, elementos};
}
const resolver = (peticion, resultado) => peticion.resolve({ok:true, json:async()=>resultado});
const turno = () => new Promise(resolve => setImmediate(resolve));

test("apagar durante reset no inicia capturas", async () => {
    const e = entorno();
    const inicio = vm.runInContext("iniciarDeteccion()", e.contexto);
    vm.runInContext("detenerDeteccion()", e.contexto);
    resolver(e.peticiones[0], {sesion:"anterior"});
    await inicio;
    assert.equal(e.peticiones.length, 1);
});

test("ignora una predicción de una ejecución anterior", async () => {
    const e = entorno();
    const inicio = vm.runInContext("iniciarDeteccion()", e.contexto);
    resolver(e.peticiones[0], {sesion:"anterior"});
    await turno();
    assert.equal(e.peticiones.length, 2);
    vm.runInContext("detenerDeteccion()", e.contexto);
    resolver(e.peticiones[1], {confirmada:true, danza:"cumbia"});
    await inicio;
    assert.equal(e.elementos.get("#cnn-danza").textContent, "");
});

test("una nueva ejecución conserva su propia sesión", async () => {
    const e = entorno();
    const anterior = vm.runInContext("iniciarDeteccion()", e.contexto);
    const nueva = vm.runInContext("iniciarDeteccion()", e.contexto);
    resolver(e.peticiones[0], {sesion:"anterior"});
    resolver(e.peticiones[1], {sesion:"nueva"});
    await turno();
    assert.equal(e.peticiones[2].opciones.body.get("sesion"), "nueva");
    vm.runInContext("detenerDeteccion()", e.contexto);
    resolver(e.peticiones[2], {});
    await Promise.all([anterior, nueva]);
});

test("el origen de build tiene prioridad y Live Server conserva Flask local", async () => {
    const vercel = entorno({api:"https://backend-prueba.example", ubicacion:{protocol:"https:", hostname:"sitio.example", port:""}});
    const live = entorno({ubicacion:{protocol:"http:", hostname:"localhost", port:"5500"}});
    for (const [e, base] of [[vercel, "https://backend-prueba.example"], [live, "http://127.0.0.1:5000"]]) {
        const inicio = vm.runInContext("iniciarDeteccion()", e.contexto);
        assert.equal(e.peticiones[0].url, base + "/api/reset");
        vm.runInContext("detenerDeteccion()", e.contexto);
        await inicio;
    }
});

test("distingue red caída, tiempo agotado y error de inferencia", async () => {
    const red = entorno();
    const inicioRed = vm.runInContext("iniciarDeteccion()", red.contexto);
    assert.equal(red.elementos.get("#estado-resultados").dataset.conexion, "pendiente");
    red.peticiones[0].reject(new TypeError("NetworkError"));
    await inicioRed;
    assert.equal(red.elementos.get("#estado-resultados").dataset.conexion, "no_disponible");

    let dispararLimite;
    const lento = entorno({temporizadores:{setTimeout: fn => { dispararLimite = fn; }, clearTimeout(){}}});
    const inicioLento = vm.runInContext("iniciarDeteccion()", lento.contexto);
    dispararLimite();
    await inicioLento;
    assert.equal(lento.elementos.get("#estado-resultados").dataset.conexion, "tiempo_agotado");

    const error = entorno();
    const inicioError = vm.runInContext("iniciarDeteccion()", error.contexto);
    resolver(error.peticiones[0], {sesion:"activa"});
    await turno();
    error.peticiones[1].resolve({status:500, ok:false, json:async()=>({error:"Falló la predicción"})});
    await inicioError;
    assert.equal(error.elementos.get("#estado-resultados").dataset.conexion, "error_prediccion");
});

test("reintenta una predicción ocupada con la misma sesión", async () => {
    let reintentar;
    const e = entorno({temporizadores:{
        setTimeout(fn, ms) { if (ms === 1000) reintentar = fn; },
        clearTimeout(){}
    }});
    const inicio = vm.runInContext("iniciarDeteccion()", e.contexto);
    resolver(e.peticiones[0], {sesion:"activa"});
    await turno();
    e.peticiones[1].resolve({status:429, ok:false, json:async()=>({error:"Servidor ocupado"})});
    await inicio;
    assert.equal(e.elementos.get("#estado-resultados").dataset.conexion, "ocupado");
    reintentar();
    await turno();
    assert.equal(e.peticiones[2].opciones.body.get("sesion"), "activa");
    resolver(e.peticiones[2], {estado:"sin_persona", confirmada:false});
    await turno();
    assert.equal(e.elementos.get("#estado-resultados").dataset.conexion, "disponible");
    vm.runInContext("detenerDeteccion()", e.contexto);
});

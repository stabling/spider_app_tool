const webAudio = require('web-audio-engine')

//将环境统一封存 防止检测
c_vm = {}
//框架配置
c_vm.memory = {
    config: {
        proxy: false
    }
};

c_vm.memory.canvas = {
    count: 0,
    fingerPrint: [
        // 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAAXNSR0IArs4c6QAAAA9JREFUGFdjZEADjKQLAAAA7gAFLaYDxAAAAABJRU5ErkJggg==',
        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAAXNSR0IArs4c6QAAAA9JREFUGFdjZEADjKQLAAAA7gAFLaYDxAAAAABJRU5ErkJggg==',
        'data:image/png;base64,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',

        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUAAAAFCAYAAACNbyblAAAAAXNSR0IArs4c6QAAAEFJREFUGFdjZMACGEFihrLqUiD6/OObz0A0WHBWnYb7lLU/JC5dfbAQLggzQfnSFuO7ej5nwSphQFbL6Mzja+dMAPs6Ewa5XLTyAAAAAElFTkSuQmCC',
        // "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUAAAAFCAYAAACNbyblAAAAAXNSR0IArs4c6QAAAEBJREFUGFdjZMACGJHFVIM2zby9zi8dLui3UV0KpGCT/81ncEEjP/symeQXS+CCbjpGDbuunGswctU6c273NRMApeIWBjNc2BwAAAAASUVORK5CYII=",
        'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAAXNSR0IArs4c6QAAAA9JREFUGFdjZEADjKQLAAAA7gAFLaYDxAAAAABJRU5ErkJggg==',
        // 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAAXNSR0IArs4c6QAAAA9JREFUGFdjZEADjKQLAAAA7gAFLaYDxAAAAABJRU5ErkJggg==',
    ]
}
c_vm.memory.listeners = {};
c_vm.memory.HTMLCollection = {};
c_vm.memory.PluginArray = {};
c_vm.memory.htmlelements = {};
c_vm.memory.publicMethodRewriting = {};
c_vm.memory.originValue = {
    navigationStart: Date.now() - 600000
};


//函数保护
//函数保护
;
;
;
;
// 最小改动版：在你原代码基础上修复 toString 泄露问题

(() => {
    "use strict";
    const $toString = Function.toString;
    const myFunction_toString_symbol = Symbol('('.concat('', ')_', (Math.random() + '').toString(36)));
    const toString = function () {
        return typeof this == 'function' && this[myFunction_toString_symbol] || $toString.call(this);
    };

    function set_native(func, key, value) {
        Object.defineProperty(func, key, {
            "enumerable": false,
            "configurable": true,
            "writable": true,
            "value": value
        })
    };
    delete Function.prototype['toString']; //删除原型链上的toString
    set_native(Function.prototype, "toString", toString); //自己定义个getter方法
    set_native(Function.prototype.toString, myFunction_toString_symbol, "function toString() { [native code] }"); //套个娃 保护一下我们定义的toString 否则就暴露了
    globalThis.c_vm.safefunction = (func, customize) => {
        if (customize) {
            set_native(func, myFunction_toString_symbol, `function ${myFunction_toString_symbol, customize.name || ''}() { [native code] }`);
        } else {
            set_native(func, myFunction_toString_symbol, `function ${myFunction_toString_symbol, func.name || ''}() { [native code] }`);
        }
    }; //导出函数到globalThis
}).call(globalThis);


/////////////////////////  原生 Object 重写
c_vm.memory.publicMethodRewriting["Object_hasOwnProperty_"] = Object.prototype.hasOwnProperty;
Object.prototype.hasOwnProperty = function hasOwnProperty(prop) {
    if (Object.getPrototypeOf(this) === Plugin.prototype) {
        switch (prop) {
            case "description":
            case "filename":
            case "item":
            case "length":
            case "name":
            case "namedItem":
                return false;
            default:
                return true;
        }
    } else {
        return c_vm.memory.publicMethodRewriting["Object_hasOwnProperty_"].call(this, prop);
    }
};
c_vm.safefunction(Object.prototype.hasOwnProperty);

c_vm.memory.publicMethodRewriting["Object_getOwnPropertyDescriptor_"] = Object.getOwnPropertyDescriptor;

Object.getOwnPropertyDescriptor = function getOwnPropertyDescriptor(obj, prop) {

    if (obj !== null || obj !== undefined) {
        switch (obj.toString()) {
            case '[object Navigator]':
                return undefined;
            case '[object HTMLDocument]':
                return undefined;   // 暂时先这么些 有几个属性确实是自己的
        }
    }
    ;

    return c_vm.memory.publicMethodRewriting["Object_getOwnPropertyDescriptor_"](obj, prop);

};
c_vm.safefunction(Object.getOwnPropertyDescriptor);


c_vm.memory.publicMethodRewriting["Object_getOwnPropertyNames_"] = Object.getOwnPropertyNames;
Object.getOwnPropertyNames = function getOwnPropertyNames(obj) {
    if (obj === null || obj === undefined) {
        return c_vm.memory.publicMethodRewriting["Object_getOwnPropertyNames_"](obj);
    }
    ;
    if (Object.getPrototypeOf(obj) === Window.prototype) {
        if (obj.pure) {
            return []
        }
        // return ['WritableStreamDefaultController', 'WindowControlsOverlayGeometryChangeEvent', 'VirtualKeyboardGeometryChangeEvent', 'TransformStreamDefaultController', 'SVGComponentTransferFunctionElement', 'SVGAnimatedPreserveAspectRatio', 'ReadableStreamDefaultController', 'RTCPeerConnectionIceErrorEvent', 'PerformanceLongAnimationFrameTiming', 'OffscreenCanvasRenderingContext2D', 'NavigationCurrentEntryChangeEvent', 'MediaStreamAudioDestinationNode', 'ContentVisibilityAutoStateChangeEvent', 'BrowserCaptureMediaStreamTrack', 'oncontentvisibilityautostatechange', 'WebTransportBidirectionalStream', 'WebTransportDatagramDuplexStream', 'AuthenticatorAssertionResponse', 'AuthenticatorAttestationResponse', 'BluetoothCharacteristicProperties', 'BluetoothRemoteGATTCharacteristic', 'PresentationConnectionAvailableEvent', 'PresentationConnectionCloseEvent', 'USBIsochronousInTransferPacket', 'USBIsochronousInTransferResult', 'USBIsochronousOutTransferPacket', 'USBIsochronousOutTransferResult', 'webkitResolveLocalFileSystemURL', 'reese84interrogatorconstructor', '__zone_symbol__requestAnimationFrame', '__zone_symbol__cancelAnimationFrame', '__zone_symbol__webkitRequestAnimationFrame', '__zone_symbol__webkitCancelAnimationFrame', '__zone_symbol__MutationObserver', '__zone_symbol__WebKitMutationObserver', '__zone_symbol__IntersectionObserver', '__zone_symbol__ononsearchpatched', '__zone_symbol__ononappinstalledpatched', '__zone_symbol__ononbeforeinstallpromptpatched', '__zone_symbol__ononbeforexrselectpatched', '__zone_symbol__ononabortpatched', '__zone_symbol__ononbeforeinputpatched', '__zone_symbol__ononbeforematchpatched', '__zone_symbol__ononbeforetogglepatched', '__zone_symbol__ononblurpatched', '__zone_symbol__ononcancelpatched', '__zone_symbol__ononcanplaypatched', '__zone_symbol__ononcanplaythroughpatched', '__zone_symbol__ononchangepatched', '__zone_symbol__ononclickpatched'
        //     , 'onbeforeprint','onbeforeunload','onunhandledrejection','onunload','onblur','onbeforeinput','onbeforematch','onbeforetoggle','onbeforeinstallprompt', 'onbeforexrselect'
        //     // ,"ttd_dom_read$","ttd_up_api","TTDUniversal$","_TTDUniversa$","ttdPixel","DigitalAnaly$","digitalAnaly$","digitalAnaly$","digitalAnaly$","i","OtTrustedTyp$","google_noFur$","GooglemKTybQ$","google_track$","OnetrustActi$","OptanonActiv$","otStubData","onYouTubeIfr$","__zone_symbo$","__zone_symbo$","__zone_symbo$","gaGlobal","_uidSdkListe$","setupUidSdk","Optanon","OneTrust","GoogleAnalyt$","ga","gaplugins","gaData"
        // ];
        return ["0", "Object", "Function", "Array", "Number", "parseFloat", "parseInt", "Infinity", "NaN", "undefined", "Boolean", "String", "Symbol", "Date", "Promise", "RegExp", "Error", "AggregateError", "EvalError", "RangeError", "ReferenceError", "SyntaxError", "TypeError", "URIError", "globalThis", "JSON", "Math", "Intl", "ArrayBuffer", "Atomics", "Uint8Array", "Int8Array", "Uint16Array", "Int16Array", "Uint32Array", "Int32Array", "Float32Array", "Float64Array", "Uint8ClampedArray", "BigUint64Array", "BigInt64Array", "DataView", "Map", "BigInt", "Set", "WeakMap", "WeakSet", "Proxy", "Reflect", "FinalizationRegistry", "WeakRef", "decodeURI", "decodeURIComponent", "encodeURI", "encodeURIComponent", "escape", "unescape", "eval", "isFinite", "isNaN", "SharedArrayBuffer", "WebAssembly", "DOMException", "URL", "webkitURL", "URLSearchParams", "EventTarget", "NamedNodeMap", "Node", "Attr", "Element", "DocumentFragment", "DOMImplementation", "Document", "XMLDocument", "CharacterData", "Text", "CDATASection", "ProcessingInstruction", "Comment", "DocumentType", "NodeList", "RadioNodeList", "HTMLCollection", "HTMLOptionsCollection", "DOMStringMap", "DOMTokenList", "StyleSheetList", "HTMLElement", "HTMLHeadElement", "HTMLTitleElement", "HTMLBaseElement", "HTMLLinkElement", "HTMLMetaElement", "HTMLStyleElement", "HTMLBodyElement", "HTMLHeadingElement", "HTMLParagraphElement", "HTMLHRElement", "HTMLPreElement", "HTMLUListElement", "HTMLOListElement", "HTMLLIElement", "HTMLMenuElement", "HTMLDListElement", "HTMLDivElement", "HTMLAnchorElement", "HTMLAreaElement", "HTMLBRElement", "HTMLButtonElement", "HTMLCanvasElement", "HTMLDataElement", "HTMLDataListElement", "HTMLDetailsElement", "HTMLDialogElement", "HTMLDirectoryElement", "HTMLFieldSetElement", "HTMLFontElement", "HTMLFormElement", "HTMLHtmlElement", "HTMLImageElement", "HTMLInputElement", "HTMLLabelElement", "HTMLLegendElement", "HTMLMapElement", "HTMLMarqueeElement", "HTMLMediaElement", "HTMLMeterElement", "HTMLModElement", "HTMLOptGroupElement", "HTMLOptionElement", "HTMLOutputElement", "HTMLPictureElement", "HTMLProgressElement", "HTMLQuoteElement", "HTMLScriptElement", "HTMLSelectElement", "HTMLSlotElement", "HTMLSourceElement", "HTMLSpanElement", "HTMLTableCaptionElement", "HTMLTableCellElement", "HTMLTableColElement", "HTMLTableElement", "HTMLTimeElement", "HTMLTableRowElement", "HTMLTableSectionElement", "HTMLTemplateElement", "HTMLTextAreaElement", "HTMLUnknownElement", "HTMLFrameElement", "HTMLFrameSetElement", "HTMLIFrameElement", "HTMLEmbedElement", "HTMLObjectElement", "HTMLParamElement", "HTMLVideoElement", "HTMLAudioElement", "HTMLTrackElement", "HTMLFormControlsCollection", "SVGElement", "SVGGraphicsElement", "SVGSVGElement", "SVGTitleElement", "SVGAnimatedString", "SVGNumber", "SVGStringList", "Event", "CloseEvent", "CustomEvent", "MessageEvent", "ErrorEvent", "HashChangeEvent", "PopStateEvent", "StorageEvent", "ProgressEvent", "PageTransitionEvent", "SubmitEvent", "UIEvent", "FocusEvent", "InputEvent", "MouseEvent", "KeyboardEvent", "TouchEvent", "CompositionEvent", "WheelEvent", "BarProp", "External", "Location", "History", "Screen", "Performance", "Navigator", "Crypto", "PluginArray", "MimeTypeArray", "Plugin", "MimeType", "FileReader", "Blob", "File", "FileList", "ValidityState", "DOMParser", "XMLSerializer", "FormData", "XMLHttpRequestEventTarget", "XMLHttpRequestUpload", "XMLHttpRequest", "WebSocket", "NodeFilter", "NodeIterator", "TreeWalker", "AbstractRange", "Range", "StaticRange", "Selection", "Storage", "CustomElementRegistry", "ElementInternals", "ShadowRoot", "MutationObserver", "MutationRecord", "Headers", "AbortController", "AbortSignal", "DOMRectReadOnly", "DOMRect", "HTMLDocument", "StyleSheet", "MediaList", "CSSStyleSheet", "CSSRule", "CSSStyleRule", "CSSMediaRule", "CSSImportRule", "CSSStyleDeclaration", "XPathException", "XPathExpression", "XPathResult", "XPathEvaluator", "Window", "onafterprint", "onbeforeprint", "onbeforeunload", "onhashchange", "onlanguagechange", "onmessage", "onmessageerror", "onoffline", "ononline", "onpagehide", "onpageshow", "onpopstate", "onrejectionhandled", "onstorage", "onunhandledrejection", "onunload", "onblur", "onerror", "onfocus", "onload", "onresize", "onscroll", "onabort", "onauxclick", "onbeforeinput", "onbeforematch", "onbeforetoggle", "oncancel", "oncanplay", "oncanplaythrough", "onchange", "onclick", "onclose", "oncontextlost", "oncontextmenu", "oncontextrestored", "oncopy", "oncuechange", "oncut", "ondblclick", "ondrag", "ondragend", "ondragenter", "ondragleave", "ondragover", "ondragstart", "ondrop", "ondurationchange", "onemptied", "onended", "onformdata", "oninput", "oninvalid", "onkeydown", "onkeypress", "onkeyup", "onloadeddata", "onloadedmetadata", "onloadstart", "onmousedown", "onmouseenter", "onmouseleave", "onmousemove", "onmouseout", "onmouseover", "onmouseup", "onpaste", "onpause", "onplay", "onplaying", "onprogress", "onratechange", "onreset", "onscrollend", "onsecuritypolicyviolation", "onseeked", "onseeking", "onselect", "onslotchange", "onstalled", "onsubmit", "onsuspend", "ontimeupdate", "ontoggle", "onvolumechange", "onwaiting", "onwebkitanimationend", "onwebkitanimationiteration", "onwebkitanimationstart", "onwebkittransitionend", "onwheel", "ontouchend", "ontouchmove", "ontouchcancel", "onautocomplete", "onautocompleteerror", "onsort", "getSelection", "length", "window", "frameElement", "frames", "self", "parent", "top", "document", "external", "location", "history", "navigator", "locationbar", "menubar", "personalbar", "scrollbars", "statusbar", "toolbar", "performance", "screen", "crypto", "origin", "localStorage", "sessionStorage", "customElements", "event", "setTimeout", "setInterval", "clearTimeout", "clearInterval", "queueMicrotask", "requestAnimationFrame", "cancelAnimationFrame", "Option", "Image", "Audio", "postMessage", "atob", "btoa", "stop", "close", "getComputedStyle", "captureEvents", "releaseEvents", "console", "name", "status", "devicePixelRatio", "innerWidth", "innerHeight", "outerWidth", "outerHeight", "pageXOffset", "pageYOffset", "screenX", "screenLeft", "screenY", "screenTop", "scrollX", "scrollY", "alert", "blur", "confirm", "focus", "moveBy", "moveTo", "open", "print", "prompt", "resizeBy", "resizeTo", "scroll", "scrollBy", "scrollTo", "AudioContext", "OfflineAudioContext", "AudioBuffer", "WebGLRenderingContext", "Worker", "DocumentTimeline", "onbeforeinstallprompt", "onbeforexrselect", "WritableStreamDefaultController", "WindowControlsOverlayGeometryChangeEvent", "VirtualKeyboardGeometryChangeEvent", "TransformStreamDefaultController", "SVGComponentTransferFunctionElement", "SVGAnimatedPreserveAspectRatio", "ReadableStreamDefaultController", "RTCPeerConnectionIceErrorEvent", "PerformanceLongAnimationFrameTiming", "OffscreenCanvasRenderingContext2D", "NavigationCurrentEntryChangeEvent", "MediaStreamAudioDestinationNode", "ContentVisibilityAutoStateChangeEvent", "BrowserCaptureMediaStreamTrack", "oncontentvisibilityautostatechange", "WebTransportBidirectionalStream", "WebTransportDatagramDuplexStream", "AuthenticatorAssertionResponse", "AuthenticatorAttestationResponse", "BluetoothCharacteristicProperties", "BluetoothRemoteGATTCharacteristic", "PresentationConnectionAvailableEvent", "PresentationConnectionCloseEvent", "USBIsochronousInTransferPacket", "USBIsochronousInTransferResult", "USBIsochronousOutTransferPacket", "USBIsochronousOutTransferResult", "webkitResolveLocalFileSystemURL", "reese84interrogatorconstructor", "__zone_symbol__requestAnimationFrame", "__zone_symbol__cancelAnimationFrame", "__zone_symbol__webkitRequestAnimationFrame", "__zone_symbol__webkitCancelAnimationFrame", "__zone_symbol__MutationObserver", "__zone_symbol__WebKitMutationObserver", "__zone_symbol__IntersectionObserver", "__zone_symbol__ononsearchpatched", "__zone_symbol__ononappinstalledpatched", "__zone_symbol__ononbeforeinstallpromptpatched", "__zone_symbol__ononbeforexrselectpatched", "__zone_symbol__ononabortpatched", "__zone_symbol__ononbeforeinputpatched", "__zone_symbol__ononbeforematchpatched", "__zone_symbol__ononbeforetogglepatched", "__zone_symbol__ononblurpatched", "__zone_symbol__ononcancelpatched", "__zone_symbol__ononcanplaypatched", "__zone_symbol__ononcanplaythroughpatched", "__zone_symbol__ononchangepatched", "__zone_symbol__ononclickpatched", "__zone_symbol__locationchangefalse", "deaprtureDatefrmt", "key", "aem_assets_string", "TravelAudienceConnect", "tac", "tacAlreadyLoaded", "lintrk", "core", "global", "System", "asap", "setImmediate", "clearImmediate", "ORIBILI", "__zone_symbol__ORIBI_historyChangedfalse", "Farenet", "TiktokJelly", "__zone_symbol__clicktrue", "__zone_symbol__scrolltrue", "__zone_symbol__pushState-C61894SGJNOBIGP6V830false", "__zone_symbol__replaceState-C61894SGJNOBIGP6V830false", "QMD_active", "QuantumMetricData", "preLoadDataQm", "chrome", "PERSISTENT", "TEMPORARY", "PerformanceObserver", "visualViewport", "reeseSkipExpirationCheck", "indexedDB"]


    }
    if (Object.getPrototypeOf(obj) === MimeTypeArray.prototype) {
        // if (obj.toString() === '[object MimeTypeArray]'){
        return ['0', '1', 'application/pdf', 'text/pdf'];
    } else if (typeof obj === 'function') {
        if (obj.toString().includes('getDetails') || obj.toString().includes('getIsInstalled') || obj.toString().includes('installState') || obj.toString().includes('runningState')) {
            return ['length', 'name'];
        }
        // debugger;
        return ['length', 'name', 'prototype'];
    } else {
        return c_vm.memory.publicMethodRewriting["Object_getOwnPropertyNames_"](obj);
    }
};
c_vm.safefunction(Object.getOwnPropertyNames);
///////////////////////////////


//代理
c_vm.proxy = function (o, obj_name) {
    if (c_vm.memory.config.proxy == false) {
        return o
    }
    ;
    return new Proxy(o, {
        set(target, property, value) {
            // console.log(obj_name, "set",target,property,value);
            return Reflect.set(...arguments);
        },
        get(target, property, receiver) {
            // console.log(obj_name, "get",target,property,target[property]);
            return target[property];
        }
    });
}


EventTarget = function EventTarget()  //构造函数
{
};
c_vm.safefunction(EventTarget);

Object.defineProperties(EventTarget.prototype, {
    [Symbol.toStringTag]: {
        value: "EventTarget",
        configurable: true
    }
});

EventTarget.prototype.addEventListener = function addEventListener(type, callback) {
    // debugger;   //为特定对象添加事件
    if (typeof (c_vm.memory.listeners) === "undefined") {
        c_vm.memory.listeners = {};
    }
    ;
    if (!(type in c_vm.memory.listeners)) {
        c_vm.memory.listeners[type] = [];
    }
    c_vm.memory.listeners[type].push(callback);
};
c_vm.safefunction(EventTarget.prototype.addEventListener);
EventTarget.prototype.dispatchEvent = function dispatchEvent(event_name) {


    if (typeof (c_vm.memory.listeners) === "undefined") {
        return;
    }

    if (typeof (c_vm.memory.listeners[event_name]) === "undefined") {
        return;
    }
    for (var i = 0; c_vm.memory.listeners[event_name].length > i; i++) {
        // c_vm.memory.listeners[this.alias_name_][event_name][i]();
        c_vm.memory.listeners[event_name][i].apply(this)
    }
    // debugger;
};
c_vm.safefunction(EventTarget.prototype.dispatchEvent);


//////   external   //////////////////
External = function External() {
    throw TypeError("Illegal constructor")
};    //千万不能加保护函数 否则与浏览器不一致了

Object.defineProperties(External.prototype, {
    [Symbol.toStringTag]: {
        value: "External",
        configurable: true
    }
});

external = {};
external.__proto__ = External.prototype;
//////   external   //////////////////


//////////////  暂时先这么补  //////////////
File = function File(bits, name) {
};
c_vm.safefunction(File);
File.prototype.lastModified = {
    toString: function toString() {
        return new Date().getTime().toString()
    }
}
Performance = function Performance() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(Performance);


Object.defineProperties(Performance.prototype, {
    [Symbol.toString]: {
        value: "Performance",
        configurable: true
    }
});

Performance.prototype.now = function now() {
    return (Date.now() - c_vm.memory.originValue.navigationStart) / 9;
};

Performance.prototype.timing = {
    "navigationStart": c_vm.memory.originValue.navigationStart
};

performance = {};
performance.__proto__ = Performance.prototype;
DocumentTimeline = function DocumentTimeline() {

};
c_vm.safefunction(Performance);

Object.defineProperties(DocumentTimeline.prototype, {
    [Symbol.toStringTag]: {
        value: "DocumentTimeline",
        configurable: true
    }
});

Object.defineProperty(DocumentTimeline.prototype, "currentTime", {
    get: function () {
        return parseFloat(((Date.now() - c_vm.memory.originValue.navigationStart) / 9).toFixed(3));
    }
})
//////////////////////////////////////////


window = globalThis;
Window = function Window() {
    //容易被检测到的  堆栈
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(Window);
Object.defineProperties(Window.prototype, {
    [Symbol.toStringTag]: {
        configurable: true,
        value: "Window",

    }
});

window.top = window;
window.self = window;

window.innerWidth = 2560;
window.innerHeight = 1271;
window.outerWidth = 2560;
window.devicePixelRatio = 1.25;
window.screenX = 40;
window.screenY = 32;
window.indexedDB = {};
window.outerHeight = 1392;
// window.history = {length: 5};
window.history = {length: 11};
window.PERSISTENT = 1;
window.TEMPORARY = 0;
window.visualViewport = {
    width: 2560,
    height: 1271,
    scale: 1
}
window.PerformanceObserver = {
    supportedEntryTypes: [
        "element",
        "event",
        "first-input",
        "largest-contentful-paint",
        "layout-shift",
        "long-animation-frame",
        "longtask",
        "mark",
        "measure",
        "navigation",
        "paint",
        "resource",
        "visibility-state"
    ]
};
screen = {
    width: 2560,
    height: 1440,
    availHeight: 1392,
    availLeft: 0,
    availTop: 0,
    availWidth: 2560,
    pixelDepth: 24,
    orientation: {type: 'landscape-primary'}
};


window.setTimeout = function setTimeout(x, d) {
    if (d === 0) {
        //x 有可能是方法 也有可能是文本
        typeof (x) == "function" ? x() : undefined;
        typeof (x) == "string" ? eval(x) : undefined;
    }
    ;
    // //x 有可能是方法 也有可能是文本
    // typeof(x) == "function"?x():undefined;
    // typeof(x) == "string"?eval(x) :undefined;
    //正确应该 生成UUID  并且保存到内存
    return 0;
};
c_vm.safefunction(window.setTimeout);
window.setInterval = function setTimeout(x, d) {
    //x 有可能是方法 也有可能是文本
    typeof (x) == "function" ? x() : undefined;
    typeof (x) == "string" ? eval(x) : undefined;
    //正确应该 生成UUID  并且保存到内存
    return 0;
};
c_vm.safefunction(window.setInterval);
window.clearTimeout = function () {
};
c_vm.safefunction(window.clearTimeout);

Worker = function Worker() {
    debugger;
};
c_vm.safefunction(Worker)

Object.defineProperty(window, "onbeforeinput", {
    enumerable: true, configurable: true,
    get: function onbeforeinput() {
    },
    set: function onbeforeinput() {
    }
})

Object.defineProperty(window, "onbeforeinstallprompt", {
    enumerable: true, configurable: true,
    get: function onbeforeinstallprompt() {
    },
    set: function onbeforeinstallprompt() {
    }
})
Object.defineProperty(window, "onbeforexrselect", {
    enumerable: true, configurable: true,
    get: function onbeforexrselect() {
    },
    set: function onbeforexrselect() {
    }
})

Object.defineProperty(window, "onbeforematch", {
    enumerable: true, configurable: true,
    get: function onbeforematch() {
    },
    set: function onbeforematch() {
    }
})
Object.defineProperty(window, "onbeforetoggle", {
    enumerable: true, configurable: true,
    get: function onbeforetoggle() {
    },
    set: function onbeforetoggle() {
    }
})
Object.defineProperty(window, "onblur", {
    enumerable: true, configurable: true,
    get: function onblur() {
    },
    set: function onblur() {
    }
})
Object.defineProperty(window, "onbeforeprint", {
    enumerable: true, configurable: true,
    get: function onbeforeprint() {
    },
    set: function onbeforeprint() {
    }
})
Object.defineProperty(window, "onbeforeunload", {
    enumerable: true, configurable: true,
    get: function onbeforeunload() {
    },
    set: function onbeforeunload() {
    }
})
Object.defineProperty(window, "onunhandledrejection", {
    enumerable: true, configurable: true,
    get: function onunhandledrejection() {
    },
    set: function onunhandledrejection() {
    }
})
Object.defineProperty(window, "onunload", {
    enumerable: true,
    configurable: true,
    get: function onunload() {
    },
    set: function onunload() {
    }
})
chrome = {};
chrome.loadTimes = function () {
};
c_vm.safefunction(chrome.loadTimes);
chrome.csi = function () {
};
c_vm.safefunction(chrome.csi);
chrome.app = {};
Object.defineProperty(chrome.app, 'isInstalled', {enumerable: true, configurable: true, writable: true, value: false});
Object.defineProperty(chrome.app, 'getDetails', {
    writable: true,
    enumerable: true,
    configurable: true,
    value: function getDetails() {
    }
});
c_vm.safefunction(chrome.app.getDetails);
Object.defineProperty(chrome.app, 'getIsInstalled', {
    writable: true,
    enumerable: true,
    configurable: true,
    value: function getIsInstalled() {
    }
});
c_vm.safefunction(chrome.app.getIsInstalled);
Object.defineProperty(chrome.app, 'installState', {
    writable: true,
    enumerable: true,
    configurable: true,
    value: function installState() {
    }
});
c_vm.safefunction(chrome.app.installState);
Object.defineProperty(chrome.app, 'runningState', {
    writable: true,
    enumerable: true,
    configurable: true,
    value: function runningState() {
    }
});
c_vm.safefunction(chrome.app.runningState);
Object.defineProperty(chrome.app, 'InstallState', {
        value: {DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed'},
        writable: true,
        enumerable: true,
        configurable: true
    }
);
Object.defineProperty(chrome.app, 'RunningState', {
    value: {CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running'},
    writable: true,
    enumerable: true,
    configurable: true
});

window.AudioContext = webAudio.AudioContext;
window.OfflineAudioContext = webAudio.OfflineAudioContext;
window.AudioBuffer = webAudio.AudioBuffer;

window.__proto__ = Window.prototype;
window = c_vm.proxy(window, "window");

c_vm.memory.window_ = function () {
    var window_ = new (function () {
    });
    window_["String"] = String;
    window_["Math"] = Math;
    window_["Uint8Array"] = Uint8Array;
    window_["Object"] = Object;
    window_["Function"] = Function;
    window_["btoa"] = window.btoa;
    window_["atob"] = window.atob;
    window_["screen"] = {orientation: {type: 'landscape-primary'}};
    window_["Error"] = Error;
    window_["console"] = console;
    window_.WebAssembly = WebAssembly;
    window_.__proto__ = Window.prototype;
    window_.pure = 1;     //标志
    return window_;

};

////////////////////////////////////////////////////////////DOM


//////////////////////////////////////////////////


Location = function Location() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(Location);

Object.defineProperties(Location.prototype, {
    [Symbol.toStringTag]: {
        value: "Location",
        configurable: false
    }
});

//book.virginaustralia.com
base_host_name = "digital.aireuropa.com"

location = {};
location.__proto__ = Location.prototype;
// location.href = '';
location.hostname = base_host_name;
location.search = "";
location.port = "";
location.protocol = "https:";
location.host = base_host_name;
location.pathname = '/dx/VADX/';
location.toString = function toString() {
    return `${location.protocol}//${location.hostname}${location.pathname}`;
};
c_vm.safefunction(location.toString);
location = c_vm.proxy(location);
////////////////////////////////////////


//////////   HTMLCollection  ///////////
Element = function Element() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(Element);

Element.prototype.getAttribute = function getAttribute(attributeName) {
    if (typeof (this[attributeName]) === "undefined") {
        // debugger;
        return null;
    }
    return this[attributeName];
};
c_vm.safefunction(Element.prototype.getAttribute);
HTMLElement = function HTMLElement() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLElement);

HTMLCollection = function HTMLCollection() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLCollection);


c_vm.memory.HTMLCollection.iterator = function values() {
    debugger;
};
c_vm.safefunction(c_vm.memory.HTMLCollection.iterator);

Object.defineProperties(HTMLCollection.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLCollection",
        configurable: true
    },
    [Symbol.iterator]: {
        value: c_vm.memory.HTMLCollection.iterator,
        configurable: true
    }
});

HTMLCollection.prototype.item = function item(index) {
    return this[index];
};
c_vm.safefunction(HTMLCollection.prototype.item);
HTMLCollection.prototype.namedItem = function namedItem(key) {
    return this[key];
};
c_vm.safefunction(HTMLCollection.prototype.namedItem);
//////////   HTMLCollection  ///////////


//////////////////////////////////////////////////////////////
c_vm.memory.HTMLScriptElement = {};
HTMLScriptElement = function HTMLScriptElement() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLScriptElement);


Object.defineProperties(HTMLScriptElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLScriptElement",
        configurable: true
    }
});

c_vm.memory.HTMLScriptElement.new = function (data) {
    var script = {tagName: "SCRIPT"};
    if (data != undefined) {
        script.src = data.src;
    }
    script.__proto__ = HTMLScriptElement.prototype;
    HTMLScriptElement.prototype.__proto__ = HTMLElement.prototype;
    HTMLElement.prototype.__proto__ = Element.prototype;
    return script;
};


//////////////// HTMLIFrameElement  ////////////////
HTMLIFrameElement = function HTMLIFrameElement() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLIFrameElement);

Object.defineProperties(HTMLIFrameElement.prototype, {
    [Symbol.toStringTag]: {
        value: 'HTMLIFrameElement',
        configurable: true
    }
});


c_vm.memory.htmlelements['iframe'] = function () {
    var iframe = new (function () {
    });
    iframe["contentWindow"] = c_vm.memory.window_();

    let window__ = function window() {
    };
    c_vm.safefunction(window__, {"name": "get window"});

    Object.defineProperty(iframe["contentWindow"], "window", {
        "get": window__
    })
    //修改gettet函数的name属性
    Object.defineProperty(
        Object.getOwnPropertyDescriptor(iframe["contentWindow"], "window").get,
        'name',
        {
            value: 'get window',
            writable: false,
            enumerable: false,
            configurable: true
        }
    )
    iframe["contentWindow"]["performance"] = {
        now: function () {
            return (Date.now() - c_vm.memory.originValue.navigationStart) / 9
        }
    }
    iframe["contentWindow"]["WebGL2RenderingContext"] = WebGL2RenderingContext;
    iframe["contentWindow"]["Audio"] = Audio;
    iframe["contentWindow"]["BigInt"] = BigInt
    iframe["contentWindow"]["indexedDB"] = {};
    iframe["contentWindow"]["devicePixelRatio"] = 1;
    iframe["contentWindow"]["document"] = c_vm.memory.document_();
    iframe["contentWindow"]["document"]["body"] = c_vm.memory.htmlelements["body"]();
    iframe["contentWindow"]["navigator"] = navigator;
    // iframe["contentWindow"]["screen"] = c_vm.memory.screen_();
    // iframe["contentWindow"]["screen"]["orientation"] = {"type": "landscape-primary"};
    iframe["contentWindow"]["chrome"] = {};
    iframe["contentWindow"]["chrome"]["loadTimes"] = function () {
    };
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["loadTimes"]);
    iframe["contentWindow"]["chrome"]["csi"] = function () {
    };
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["csi"]);

    iframe["contentWindow"]["chrome"]["app"] = {};
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'isInstalled', {
        enumerable: true,
        configurable: true,
        writable: true,
        value: false
    });
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'getDetails', {
        writable: true,
        enumerable: true,
        configurable: true,
        value: function getDetails() {
        }
    });
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["app"]["getDetails"]);
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'getIsInstalled', {
        writable: true,
        enumerable: true,
        configurable: true,
        value: function getIsInstalled() {
        }
    });
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["app"]["getIsInstalled"]);
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'installState', {
        writable: true,
        enumerable: true,
        configurable: true,
        value: function installState() {
        }
    });
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["app"]["installState"]);
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'runningState', {
        writable: true,
        enumerable: true,
        configurable: true,
        value: function runningState() {
        }
    });
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["app"]["runningState"]);
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'InstallState', {
            value: {DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed'},
            writable: true,
            enumerable: true,
            configurable: true
        }
    );
    Object.defineProperty(iframe["contentWindow"]["chrome"]["app"], 'RunningState', {
        value: {CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running'},
        writable: true,
        enumerable: true,
        configurable: true
    });
    iframe["contentDocument"] = c_vm.memory.document_();

    iframe["contentDocument"]["body"] = c_vm.memory.htmlelements["body"]();
    iframe["contentDocument"]["implementation"] = {};
    iframe["contentDocument"]["implementation"]["createHTMLDocument"] = function createHTMLDocument(namespaceURI, qualifiedNameStr, documentType) {
        return c_vm.memory.document_();
    };
    c_vm.safefunction(iframe["contentDocument"]["implementation"]["createHTMLDocument"]);


    // //////////////////////////////////////////////////////////////////////////
    // iframe.parentElement = {removeChild: function removeChild(x){}};
    iframe["parentNode"] = {
        "__proto__": {
            removeChild: function () {

            }
        }
    }


    iframe.style = {};
    // iframe.style.__proto__ = CSSStyleDeclaration.prototype;
    iframe.__proto__ = HTMLIFrameElement.prototype;
    HTMLIFrameElement.prototype.__proto__ = HTMLElement.prototype;
    HTMLElement.prototype.__proto__ = Element.prototype;
    Element.prototype.__proto__ = EventTarget.prototype;
    return iframe;
}

c_vm.memory.htmlelements['iframe1'] = function () {
    var iframe = new (function () {
    });
    iframe["contentWindow"] = c_vm.memory.window_();

    Object.defineProperty(iframe["contentWindow"], "window", {
        "get": function window() {
            return iframe["contentWindow"]
        }
    })
    // iframe["contentWindow"]["performance"] = {
    //     now: (Date.now() - c_vm.memory.originValue.navigationStart + 1000000) / 199
    // }
    iframe["contentWindow"]["WebGL2RenderingContext"] = WebGL2RenderingContext;
    iframe["contentWindow"]["Audio"] = Audio;
    iframe["contentWindow"]["indexedDB"] = {};
    iframe["contentWindow"]["devicePixelRatio"] = 1.25;
    iframe["contentWindow"]["document"] = c_vm.memory.document_();
    iframe["contentWindow"]["document"]["body"] = c_vm.memory.htmlelements["body"]();
    iframe["contentWindow"]["navigator"] = navigator;
    // iframe["contentWindow"]["screen"] = c_vm.memory.screen_();
    // iframe["contentWindow"]["screen"]["orientation"] = {"type": "landscape-primary"};
    iframe["contentWindow"]["chrome"] = {};
    iframe["contentWindow"]["chrome"]["loadTimes"] = function () {
    };
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["loadTimes"]);
    iframe["contentWindow"]["chrome"]["csi"] = function () {
    };
    c_vm.safefunction(iframe["contentWindow"]["chrome"]["csi"]);

    iframe["contentDocument"] = c_vm.memory.document_();

    iframe["contentDocument"]["body"] = c_vm.memory.htmlelements["body"]();
    iframe["contentDocument"]["implementation"] = {};
    iframe["contentDocument"]["implementation"]["createHTMLDocument"] = function createHTMLDocument(namespaceURI, qualifiedNameStr, documentType) {
        return c_vm.memory.document_();
    };
    c_vm.safefunction(iframe["contentDocument"]["implementation"]["createHTMLDocument"]);

    iframe.style = {};
    // iframe.style.__proto__ = CSSStyleDeclaration.prototype;
    iframe.__proto__ = HTMLIFrameElement.prototype;
    HTMLIFrameElement.prototype.__proto__ = HTMLElement.prototype;
    HTMLElement.prototype.__proto__ = Element.prototype;
    Element.prototype.__proto__ = EventTarget.prototype;
    return iframe;

}

////////////////////////////////////////////////////
HTMLBodyElement = function HTMLBodyElement() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLBodyElement);


Object.defineProperties(HTMLBodyElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLBodyElement",
        configurable: true
    }
});

HTMLBodyElement.prototype.insertBefore = function insertBefore() {
};
c_vm.safefunction(HTMLBodyElement.prototype.insertBefore);

c_vm.memory.htmlelements["body"] = function () {
    var body = new (function () {
    });
    body.removeChild = function removeChild(e) {
    };
    c_vm.safefunction(body.removeChild);
    body.appendChild = function appendChild(e) {
    };
    c_vm.safefunction(body.appendChild);
    body.getAttribute = function getAttribute(e) {
        if (e == 'inited') {
            return null;
        } else {
            debugger
        }
    };
    c_vm.safefunction(body.getAttribute);
    body.firstChild = null;
    /////////////////////////////////////////////
    body.__proto__ = HTMLBodyElement.prototype;
    HTMLBodyElement.prototype.__proto__ = HTMLElement.prototype;
    HTMLElement.prototype.__proto__ = Element.prototype;
    return c_vm.proxy(body);
}


HTMLHtmlElement = function HTMLHtmlElement() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLHtmlElement);

Object.defineProperties(HTMLHtmlElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLHtmlElement",
        configurable: true
    }
});

c_vm.memory.htmlelements["htmlHtmlElement"] = function () {
    var htmlHtmlElement = new (function () {
    });
    /////////////////////////////////////////////
    /////////////////////////////////////////////
    htmlHtmlElement.__proto__ = HTMLHtmlElement.prototype;
    HTMLHtmlElement.prototype.__proto__ = HTMLElement.prototype;
    HTMLElement.prototype.__proto__ = Element.prototype;
    return htmlHtmlElement;   //暂时先不代理这个对象
}

HTMLDivElement = function HTMLDivElement() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLDivElement);


Object.defineProperties(HTMLDivElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLDivElement",
        configurable: true
    }
});


//真实的div
c_vm.memory.htmlelements["div"] = function () {
    var div = new (function () {
    });
    /////////////////////////////////////////////
    div.align = "";
    div.host = "pay.qq.com";
    div.parentElement = {
        removeChild: function removeChild(x) {
        }
    };
    div.addEventListener = function addEventListener() {

    };
    c_vm.safefunction(div.addEventListener);
    div.setAttribute = function setAttribute(k, v) {
        this[k] = v;
    };
    c_vm.safefunction(div.setAttribute);
    div.style = c_vm.memory.htmlelements["style"]();
    div.querySelector = function querySelector(selectors) {
        if (selectors === "iframe") return {"contentWindow": c_vm.memory.htmlelements['iframe1']()["contentWindow"]}
    }
    /////////////////////////////////////////////
    div.__proto__ = HTMLDivElement.prototype;
    return c_vm.proxy(div);
}


///////////////////////////////////////////////////////////
Document = function Document() {//构造函数
};
c_vm.safefunction(Document);
Object.defineProperties(Document.prototype, {
    [Symbol.toStringTag]: {
        value: "Document",
        configurable: true
    }
});


HTMLDocument = function HTMLDocument() {
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLDocument);

Object.defineProperties(HTMLDocument.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLDocument",
        configurable: true
    }
});


CSSStyleDeclaration = function CSSStyleDeclaration() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(CSSStyleDeclaration);

Object.defineProperties(CSSStyleDeclaration.prototype, {
    [Symbol.toStringTag]: {
        value: 'CSSStyleDeclaration',
        configurable: true
    }
});


c_vm.memory.htmlelements["style"] = function () {
    var style = new (function () {
    });
    style = {
        accentColor: "",
        additiveSymbols: "",
        alignContent: "",
        alignItems: "",
        alignSelf: "",
        alignmentBaseline: "",
        all: "",
        animation: "",
        animationComposition: "",
        animationDelay: "",
        animationDirection: "",
        animationDuration: "",
        animationFillMode: "",
        animationIterationCount: "",
        animationName: "",
        animationPlayState: "",
        animationRange: "",
        animationRangeEnd: "",
        animationRangeStart: "",
        animationTimeline: "",
        animationTimingFunction: "",
        appRegion: "",
        appearance: "",
        ascentOverride: "",
        aspectRatio: "",
        backdropFilter: "",
        backfaceVisibility: "",
        background: "",
        backgroundAttachment: "",
        backgroundBlendMode: "",
        backgroundClip: "",
        backgroundColor: "",
        backgroundImage: "",
        backgroundOrigin: "",
        backgroundPosition: "",
        backgroundPositionX: "",
        backgroundPositionY: "",
        backgroundRepeat: "",
        backgroundSize: "",
        basePalette: "",
        baselineShift: "",
        baselineSource: "",
        blockSize: "",
        border: "",
        borderBlock: "",
        borderBlockColor: "",
        borderBlockEnd: "",
        borderBlockEndColor: "",
        borderBlockEndStyle: "",
        borderBlockEndWidth: "",
        borderBlockStart: "",
        borderBlockStartColor: "",
        borderBlockStartStyle: "",
        borderBlockStartWidth: "",
        borderBlockStyle: "",
        borderBlockWidth: "",
        borderBottom: "",
        borderBottomColor: "",
        borderBottomLeftRadius: "",
        borderBottomRightRadius: "",
        borderBottomStyle: "",
        borderBottomWidth: "",
        borderCollapse: "",
        borderColor: "",
        borderEndEndRadius: "",
        borderEndStartRadius: "",
        borderImage: "",
        borderImageOutset: "",
        borderImageRepeat: "",
        borderImageSlice: "",
        borderImageSource: "",
        borderImageWidth: "",
        borderInline: "",
        borderInlineColor: "",
        borderInlineEnd: "",
        borderInlineEndColor: "",
        borderInlineEndStyle: "",
        borderInlineEndWidth: "",
        borderInlineStart: "",
        borderInlineStartColor: "",
        borderInlineStartStyle: "",
        borderInlineStartWidth: "",
        borderInlineStyle: "",
        borderInlineWidth: "",
        borderLeft: "",
        borderLeftColor: "",
        borderLeftStyle: "",
        borderLeftWidth: "",
        borderRadius: "",
        borderRight: "",
        borderRightColor: "",
        borderRightStyle: "",
        borderRightWidth: "",
        borderSpacing: "",
        borderStartEndRadius: "",
        borderStartStartRadius: "",
        borderStyle: "",
        borderTop: "",
        borderTopColor: "",
        borderTopLeftRadius: "",
        borderTopRightRadius: "",
        borderTopStyle: "",
        borderTopWidth: "",
        borderWidth: "",
        bottom: "",
        boxShadow: "",
        boxSizing: "",
        breakAfter: "",
        breakBefore: "",
        breakInside: "",
        bufferedRendering: "",
        captionSide: "",
        caretColor: "",
        clear: "",
        clip: "",
        clipPath: "",
        clipRule: "",
        color: "",
        colorInterpolation: "",
        colorInterpolationFilters: "",
        colorRendering: "",
        colorScheme: "",
        columnCount: "",
        columnFill: "",
        columnGap: "",
        columnRule: "",
        columnRuleColor: "",
        columnRuleStyle: "",
        columnRuleWidth: "",
        columnSpan: "",
        columnWidth: "",
        columns: "",
        contain: "",
        containIntrinsicBlockSize: "",
        containIntrinsicHeight: "",
        containIntrinsicInlineSize: "",
        containIntrinsicSize: "",
        containIntrinsicWidth: "",
        container: "",
        containerName: "",
        containerType: "",
        content: "",
        contentVisibility: "",
        counterIncrement: "",
        counterReset: "",
        counterSet: "",
        cursor: "",
        cx: "",
        cy: "",
        d: "",
        descentOverride: "",
        direction: "",
        display: "",
        dominantBaseline: "",
        emptyCells: "",
        fallback: "",
        fieldSizing: "",
        fill: "",
        fillOpacity: "",
        fillRule: "",
        filter: "",
        flex: "",
        flexBasis: "",
        flexDirection: "",
        flexFlow: "",
        flexGrow: "",
        flexShrink: "",
        flexWrap: "",
        float: "",
        floodColor: "",
        floodOpacity: "",
        font: "",
        fontDisplay: "",
        fontFamily: "",
        fontFeatureSettings: "",
        fontKerning: "",
        fontOpticalSizing: "",
        fontPalette: "",
        fontSize: "",
        fontStretch: "",
        fontStyle: "",
        fontSynthesis: "",
        fontSynthesisSmallCaps: "",
        fontSynthesisStyle: "",
        fontSynthesisWeight: "",
        fontVariant: "",
        fontVariantAlternates: "",
        fontVariantCaps: "",
        fontVariantEastAsian: "",
        fontVariantLigatures: "",
        fontVariantNumeric: "",
        fontVariantPosition: "",
        fontVariationSettings: "",
        fontWeight: "",
        forcedColorAdjust: "",
        gap: "",
        grid: "",
        gridArea: "",
        gridAutoColumns: "",
        gridAutoFlow: "",
        gridAutoRows: "",
        gridColumn: "",
        gridColumnEnd: "",
        gridColumnGap: "",
        gridColumnStart: "",
        gridGap: "",
        gridRow: "",
        gridRowEnd: "",
        gridRowGap: "",
        gridRowStart: "",
        gridTemplate: "",
        gridTemplateAreas: "",
        gridTemplateColumns: "",
        gridTemplateRows: "",
        height: "",
        hyphenateCharacter: "",
        hyphenateLimitChars: "",
        hyphens: "",
        imageOrientation: "",
        imageRendering: "",
        inherits: "",
        initialLetter: "",
        initialValue: "",
        inlineSize: "",
        inset: "",
        insetBlock: "",
        insetBlockEnd: "",
        insetBlockStart: "",
        insetInline: "",
        insetInlineEnd: "",
        insetInlineStart: "",
        isolation: "",
        justifyContent: "",
        justifyItems: "",
        justifySelf: "",
        left: "",
        letterSpacing: "",
        lightingColor: "",
        lineBreak: "",
        lineGapOverride: "",
        lineHeight: "",
        listStyle: "",
        listStyleImage: "",
        listStylePosition: "",
        listStyleType: "",
        margin: "",
        marginBlock: "",
        marginBlockEnd: "",
        marginBlockStart: "",
        marginBottom: "",
        marginInline: "",
        marginInlineEnd: "",
        marginInlineStart: "",
        marginLeft: "",
        marginRight: "",
        marginTop: "",
        marker: "",
        markerEnd: "",
        markerMid: "",
        markerStart: "",
        mask: "",
        maskClip: "",
        maskComposite: "",
        maskImage: "",
        maskMode: "",
        maskOrigin: "",
        maskPosition: "",
        maskRepeat: "",
        maskSize: "",
        maskType: "",
        mathDepth: "",
        mathShift: "",
        mathStyle: "",
        maxBlockSize: "",
        maxHeight: "",
        maxInlineSize: "",
        maxWidth: "",
        minBlockSize: "",
        minHeight: "",
        minInlineSize: "",
        minWidth: "",
        mixBlendMode: "",
        negative: "",
        objectFit: "",
        objectPosition: "",
        objectViewBox: "",
        offset: "",
        offsetAnchor: "",
        offsetDistance: "",
        offsetPath: "",
        offsetPosition: "",
        offsetRotate: "",
        opacity: "",
        order: "",
        orphans: "",
        outline: "",
        outlineColor: "",
        outlineOffset: "",
        outlineStyle: "",
        outlineWidth: "",
        overflow: "",
        overflowAnchor: "",
        overflowClipMargin: "",
        overflowWrap: "",
        overflowX: "",
        overflowY: "",
        overlay: "",
        overrideColors: "",
        overscrollBehavior: "",
        overscrollBehaviorBlock: "",
        overscrollBehaviorInline: "",
        overscrollBehaviorX: "",
        overscrollBehaviorY: "",
        pad: "",
        padding: "",
        paddingBlock: "",
        paddingBlockEnd: "",
        paddingBlockStart: "",
        paddingBottom: "",
        paddingInline: "",
        paddingInlineEnd: "",
        paddingInlineStart: "",
        paddingLeft: "",
        paddingRight: "",
        paddingTop: "",
        page: "",
        pageBreakAfter: "",
        pageBreakBefore: "",
        pageBreakInside: "",
        pageOrientation: "",
        paintOrder: "",
        perspective: "",
        perspectiveOrigin: "",
        placeContent: "",
        placeItems: "",
        placeSelf: "",
        pointerEvents: "",
        position: "",
        prefix: "",
        quotes: "",
        r: "",
        range: "",
        resize: "",
        right: "",
        rotate: "",
        rowGap: "",
        rubyPosition: "",
        rx: "",
        ry: "",
        scale: "",
        scrollBehavior: "",
        scrollMargin: "",
        scrollMarginBlock: "",
        scrollMarginBlockEnd: "",
        scrollMarginBlockStart: "",
        scrollMarginBottom: "",
        scrollMarginInline: "",
        scrollMarginInlineEnd: "",
        scrollMarginInlineStart: "",
        scrollMarginLeft: "",
        scrollMarginRight: "",
        scrollMarginTop: "",
        scrollPadding: "",
        scrollPaddingBlock: "",
        scrollPaddingBlockEnd: "",
        scrollPaddingBlockStart: "",
        scrollPaddingBottom: "",
        scrollPaddingInline: "",
        scrollPaddingInlineEnd: "",
        scrollPaddingInlineStart: "",
        scrollPaddingLeft: "",
        scrollPaddingRight: "",
        scrollPaddingTop: "",
        scrollSnapAlign: "",
        scrollSnapStop: "",
        scrollSnapType: "",
        scrollTimeline: "",
        scrollTimelineAxis: "",
        scrollTimelineName: "",
        scrollbarColor: "",
        scrollbarGutter: "",
        scrollbarWidth: "",
        shapeImageThreshold: "",
        shapeMargin: "",
        shapeOutside: "",
        shapeRendering: "",
        size: "",
        sizeAdjust: "",
        speak: "",
        speakAs: "",
        src: "",
        stopColor: "",
        stopOpacity: "",
        stroke: "",
        strokeDasharray: "",
        strokeDashoffset: "",
        strokeLinecap: "",
        strokeLinejoin: "",
        strokeMiterlimit: "",
        strokeOpacity: "",
        strokeWidth: "",
        suffix: "",
        symbols: "",
        syntax: "",
        system: "",
        tabSize: "",
        tableLayout: "",
        textAlign: "",
        textAlignLast: "",
        textAnchor: "",
        textCombineUpright: "",
        textDecoration: "",
        textDecorationColor: "",
        textDecorationLine: "",
        textDecorationSkipInk: "",
        textDecorationStyle: "",
        textDecorationThickness: "",
        textEmphasis: "",
        textEmphasisColor: "",
        textEmphasisPosition: "",
        textEmphasisStyle: "",
        textIndent: "",
        textOrientation: "",
        textOverflow: "",
        textRendering: "",
        textShadow: "",
        textSizeAdjust: "",
        textSpacingTrim: "",
        textTransform: "",
        textUnderlineOffset: "",
        textUnderlinePosition: "",
        textWrap: "",
        timelineScope: "",
        top: "",
        touchAction: "",
        transform: "",
        transformBox: "",
        transformOrigin: "",
        transformStyle: "",
        transition: "",
        transitionBehavior: "",
        transitionDelay: "",
        transitionDuration: "",
        transitionProperty: "",
        transitionTimingFunction: "",
        translate: "",
        unicodeBidi: "",
        unicodeRange: "",
        userSelect: "",
        vectorEffect: "",
        verticalAlign: "",
        viewTimeline: "",
        viewTimelineAxis: "",
        viewTimelineInset: "",
        viewTimelineName: "",
        viewTransitionName: "",
        visibility: "",
        webkitAlignContent: "",
        webkitAlignItems: "",
        webkitAlignSelf: "",
        webkitAnimation: "",
        webkitAnimationDelay: "",
        webkitAnimationDirection: "",
        webkitAnimationDuration: "",
        webkitAnimationFillMode: "",
        webkitAnimationIterationCount: "",
        webkitAnimationName: "",
        webkitAnimationPlayState: "",
        webkitAnimationTimingFunction: "",
        webkitAppRegion: "",
        webkitAppearance: "",
        webkitBackfaceVisibility: "",
        webkitBackgroundClip: "",
        webkitBackgroundOrigin: "",
        webkitBackgroundSize: "",
        webkitBorderAfter: "",
        webkitBorderAfterColor: "",
        webkitBorderAfterStyle: "",
        webkitBorderAfterWidth: "",
        webkitBorderBefore: "",
        webkitBorderBeforeColor: "",
        webkitBorderBeforeStyle: "",
        webkitBorderBeforeWidth: "",
        webkitBorderBottomLeftRadius: "",
        webkitBorderBottomRightRadius: "",
        webkitBorderEnd: "",
        webkitBorderEndColor: "",
        webkitBorderEndStyle: "",
        webkitBorderEndWidth: "",
        webkitBorderHorizontalSpacing: "",
        webkitBorderImage: "",
        webkitBorderRadius: "",
        webkitBorderStart: "",
        webkitBorderStartColor: "",
        webkitBorderStartStyle: "",
        webkitBorderStartWidth: "",
        webkitBorderTopLeftRadius: "",
        webkitBorderTopRightRadius: "",
        webkitBorderVerticalSpacing: "",
        webkitBoxAlign: "",
        webkitBoxDecorationBreak: "",
        webkitBoxDirection: "",
        webkitBoxFlex: "",
        webkitBoxOrdinalGroup: "",
        webkitBoxOrient: "",
        webkitBoxPack: "",
        webkitBoxReflect: "",
        webkitBoxShadow: "",
        webkitBoxSizing: "",
        webkitClipPath: "",
        webkitColumnBreakAfter: "",
        webkitColumnBreakBefore: "",
        webkitColumnBreakInside: "",
        webkitColumnCount: "",
        webkitColumnGap: "",
        webkitColumnRule: "",
        webkitColumnRuleColor: "",
        webkitColumnRuleStyle: "",
        webkitColumnRuleWidth: "",
        webkitColumnSpan: "",
        webkitColumnWidth: "",
        webkitColumns: "",
        webkitFilter: "",
        webkitFlex: "",
        webkitFlexBasis: "",
        webkitFlexDirection: "",
        webkitFlexFlow: "",
        webkitFlexGrow: "",
        webkitFlexShrink: "",
        webkitFlexWrap: "",
        webkitFontFeatureSettings: "",
        webkitFontSmoothing: "",
        webkitHyphenateCharacter: "",
        webkitJustifyContent: "",
        webkitLineBreak: "",
        webkitLineClamp: "",
        webkitLocale: "",
        webkitLogicalHeight: "",
        webkitLogicalWidth: "",
        webkitMarginAfter: "",
        webkitMarginBefore: "",
        webkitMarginEnd: "",
        webkitMarginStart: "",
        webkitMask: "",
        webkitMaskBoxImage: "",
        webkitMaskBoxImageOutset: "",
        webkitMaskBoxImageRepeat: "",
        webkitMaskBoxImageSlice: "",
        webkitMaskBoxImageSource: "",
        webkitMaskBoxImageWidth: "",
        webkitMaskClip: "",
        webkitMaskComposite: "",
        webkitMaskImage: "",
        webkitMaskOrigin: "",
        webkitMaskPosition: "",
        webkitMaskPositionX: "",
        webkitMaskPositionY: "",
        webkitMaskRepeat: "",
        webkitMaskSize: "",
        webkitMaxLogicalHeight: "",
        webkitMaxLogicalWidth: "",
        webkitMinLogicalHeight: "",
        webkitMinLogicalWidth: "",
        webkitOpacity: "",
        webkitOrder: "",
        webkitPaddingAfter: "",
        webkitPaddingBefore: "",
        webkitPaddingEnd: "",
        webkitPaddingStart: "",
        webkitPerspective: "",
        webkitPerspectiveOrigin: "",
        webkitPerspectiveOriginX: "",
        webkitPerspectiveOriginY: "",
        webkitPrintColorAdjust: "",
        webkitRtlOrdering: "",
        webkitRubyPosition: "",
        webkitShapeImageThreshold: "",
        webkitShapeMargin: "",
        webkitShapeOutside: "",
        webkitTapHighlightColor: "",
        webkitTextCombine: "",
        webkitTextDecorationsInEffect: "",
        webkitTextEmphasis: "",
        webkitTextEmphasisColor: "",
        webkitTextEmphasisPosition: "",
        webkitTextEmphasisStyle: "",
        webkitTextFillColor: "",
        webkitTextOrientation: "",
        webkitTextSecurity: "",
        webkitTextSizeAdjust: "",
        webkitTextStroke: "",
        webkitTextStrokeColor: "",
        webkitTextStrokeWidth: "",
        webkitTransform: "",
        webkitTransformOrigin: "",
        webkitTransformOriginX: "",
        webkitTransformOriginY: "",
        webkitTransformOriginZ: "",
        webkitTransformStyle: "",
        webkitTransition: "",
        webkitTransitionDelay: "",
        webkitTransitionDuration: "",
        webkitTransitionProperty: "",
        webkitTransitionTimingFunction: "",
        webkitUserDrag: "",
        webkitUserModify: "",
        webkitUserSelect: "",
        webkitWritingMode: "",
        whiteSpace: "",
        whiteSpaceCollapse: "",
        widows: "",
        width: "",
        willChange: "",
        wordBreak: "",
        wordSpacing: "",
        wordWrap: "",
        writingMode: "",
        x: "",
        y: "",
        zIndex: "",
        zoom: ""
    };
    /////////////////////////////////////////////
    /////////////////////////////////////////////
    style.__proto__ = CSSStyleDeclaration.prototype;
    return c_vm.proxy(style);
};

HTMLMediaElement = function HTMLMediaElement() {//构造函数
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLMediaElement);
Object.defineProperties(HTMLMediaElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLMediaElement",
        configurable: true
    }
});

HTMLMediaElement.prototype.src = '';
HTMLMediaElement.prototype.currentSrc = '';
HTMLMediaElement.prototype.networkState = 0;
HTMLMediaElement.prototype.preload = 'metadata';
HTMLMediaElement.prototype.readyState = 0;
HTMLMediaElement.prototype.currentTime = 0;
HTMLMediaElement.prototype.duration = NaN;
HTMLMediaElement.prototype.defaultPlaybackRate = 1;
HTMLMediaElement.prototype.playbackRate = 1;
HTMLMediaElement.prototype.volume = 1;
HTMLMediaElement.prototype.webkitAudioDecodedByteCount = 0;
HTMLMediaElement.prototype.webkitVideoDecodedByteCount = 0;
HTMLMediaElement.prototype.NETWORK_EMPTY = 0;
HTMLMediaElement.prototype.NETWORK_IDLE = 1;
HTMLMediaElement.prototype.NETWORK_LOADING = 2;
HTMLMediaElement.prototype.NETWORK_NO_SOURCE = 3;
HTMLMediaElement.prototype.HAVE_NOTHING = 0;
HTMLMediaElement.prototype.HAVE_METADATA = 1;
HTMLMediaElement.prototype.HAVE_CURRENT_DATA = 2;
HTMLMediaElement.prototype.HAVE_FUTURE_DATA = 3;
HTMLMediaElement.prototype.HAVE_ENOUGH_DATA = 4;
HTMLMediaElement.prototype.addTextTrack = function addTextTrack() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.addTextTrack);
HTMLMediaElement.prototype.canPlayType = function canPlayType(mediaType) {
    // debugger;
    switch (mediaType) {
        case "video/ogg; codecs=\"theora\"":
            return '';
        case "video/mp4; codecs=\"avc1.42E01E\"":
            return 'probably';
        case "video/webm; codecs=\"vp8, vorbis\"":
            return 'probably';
        case "audio/ogg; codecs=\"vorbis\"":
            return 'probably';
        case "audio/mpeg":
            return 'probably';
        case "audio/wav; codecs=\"1\"":
            return 'probably';
        case "audio/x-m4a;":
            return 'maybe';
        case "audio/aac;":
            return 'probably';
        case "video/mp4; codecs=\"avc1.4D401E\"":
            return 'probably';
    }
    ;
    return '';   ///这里别瞎改把自己坑了
};
c_vm.safefunction(HTMLMediaElement.prototype.canPlayType);
HTMLMediaElement.prototype.captureStream = function captureStream() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.captureStream);
HTMLMediaElement.prototype.load = function load() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.load);
HTMLMediaElement.prototype.pause = function pause() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.pause);
HTMLMediaElement.prototype.play = function play() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.play);
HTMLMediaElement.prototype.sinkId = '';
HTMLMediaElement.prototype.setSinkId = function setSinkId() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.setSinkId);
HTMLMediaElement.prototype.setMediaKeys = function setMediaKeys() {
    debugger;
};
c_vm.safefunction(HTMLMediaElement.prototype.setMediaKeys);
HTMLVideoElement = function HTMLVideoElement() {//构造函数
};
c_vm.safefunction(HTMLVideoElement);
Object.defineProperties(HTMLVideoElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLVideoElement",
        configurable: true
    }
});

HTMLVideoElement.prototype.width = 0;
HTMLVideoElement.prototype.height = 0;
HTMLVideoElement.prototype.videoWidth = 0;
HTMLVideoElement.prototype.videoHeight = 0;
HTMLVideoElement.prototype.poster = '';
HTMLVideoElement.prototype.webkitDecodedFrameCount = 0;
HTMLVideoElement.prototype.webkitDroppedFrameCount = 0;
HTMLVideoElement.prototype.cancelVideoFrameCallback = function cancelVideoFrameCallback() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.cancelVideoFrameCallback);
HTMLVideoElement.prototype.requestPictureInPicture = function requestPictureInPicture() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.requestPictureInPicture);
HTMLVideoElement.prototype.requestVideoFrameCallback = function requestVideoFrameCallback() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.requestVideoFrameCallback);
HTMLVideoElement.prototype.getVideoPlaybackQuality = function getVideoPlaybackQuality() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.getVideoPlaybackQuality);
HTMLVideoElement.prototype.webkitEnterFullScreen = function webkitEnterFullScreen() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.webkitEnterFullScreen);
HTMLVideoElement.prototype.webkitEnterFullscreen = function webkitEnterFullscreen() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.webkitEnterFullscreen);
HTMLVideoElement.prototype.webkitExitFullScreen = function webkitExitFullScreen() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.webkitExitFullScreen);
HTMLVideoElement.prototype.webkitExitFullscreen = function webkitExitFullscreen() {
    debugger;
};
c_vm.safefunction(HTMLVideoElement.prototype.webkitExitFullscreen);


c_vm.memory.htmlelements["video"] = function () {
    var video = new (function () {
    });
    /////////////////////////////////////////////
    /////////////////////////////////////////////
    video.__proto__ = HTMLVideoElement.prototype;
    HTMLVideoElement.prototype.__proto__ = HTMLMediaElement.prototype;
    return c_vm.proxy(video);
}
HTMLAudioElement = function HTMLAudioElement() {//构造函数

};
c_vm.safefunction(HTMLAudioElement);
Object.defineProperties(HTMLAudioElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLAudioElement",
        configurable: true
    }
});

c_vm.memory.htmlelements["audio"] = function () {
    var audio = new (function () {
    });
    audio.__proto__ = HTMLAudioElement.prototype;
    HTMLAudioElement.prototype.__proto__ = HTMLMediaElement.prototype;
    return c_vm.proxy(audio);
};

Audio = function Audio() {
};
c_vm.safefunction(Audio);

Object.defineProperties(Audio.prototype, {
    [Symbol.toStringTag]: {
        value: "Audio",
        configurable: true
    }
});

Audio.prototype = HTMLAudioElement.prototype;
HTMLAudioElement.prototype.__proto__ = HTMLMediaElement.prototype;


WebGLRenderingContext = function WebGLRenderingContext() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(WebGLRenderingContext);

Object.defineProperties(WebGLRenderingContext.prototype, {
    [Symbol.toStringTag]: {
        value: "WebGLRenderingContext",
        configurable: true
    }
})
WebGLRenderingContext.prototype.getParameter = function getParameter(x) {
    throw TypeError("Illegal invocation");

};
c_vm.safefunction(WebGLRenderingContext.prototype.getParameter);


function WebGL2RenderingContext() {
    throw TypeError("Illegal constructor");
};c_vm.safefunction(WebGL2RenderingContext);

Object.defineProperties(WebGL2RenderingContext.prototype, {
    [Symbol.toStringTag]: {
        value: "WebGL2RenderingContext",
        configurable: true
    }
});

WebGL2RenderingContext.prototype.drawingBufferColorSpace = "srgb";
WebGL2RenderingContext.prototype.drawingBufferFormat = 32856;
WebGL2RenderingContext.prototype.drawingBufferHeight = 150;
WebGL2RenderingContext.prototype.drawingBufferWidth = 300;
WebGL2RenderingContext.prototype.unpackColorSpace = "srgb";

WebGL2RenderingContext.prototype.ACTIVE_ATTRIBUTES = 35721;
WebGL2RenderingContext.prototype.ACTIVE_TEXTURE = 34016;
WebGL2RenderingContext.prototype.ACTIVE_UNIFORMS = 35718;
WebGL2RenderingContext.prototype.ALIASED_LINE_WIDTH_RANGE = 33902;
WebGL2RenderingContext.prototype.ALIASED_POINT_SIZE_RANGE = 33901;
WebGL2RenderingContext.prototype.ALPHA = 6406;
WebGL2RenderingContext.prototype.ALPHA_BITS = 3413;
WebGL2RenderingContext.prototype.ALWAYS = 519;
WebGL2RenderingContext.prototype.ARRAY_BUFFER = 34962;
WebGL2RenderingContext.prototype.ARRAY_BUFFER_BINDING = 34964;
WebGL2RenderingContext.prototype.ATTACHED_SHADERS = 35717;
WebGL2RenderingContext.prototype.BACK = 1029;
WebGL2RenderingContext.prototype.BLEND = 3042;
WebGL2RenderingContext.prototype.BLEND_COLOR = 32773;
WebGL2RenderingContext.prototype.BLEND_DST_ALPHA = 32970;
WebGL2RenderingContext.prototype.BLEND_DST_RGB = 32968;
WebGL2RenderingContext.prototype.BLEND_EQUATION = 32777;
WebGL2RenderingContext.prototype.BLEND_EQUATION_ALPHA = 34877;
WebGL2RenderingContext.prototype.BLEND_EQUATION_RGB = 32777;
WebGL2RenderingContext.prototype.BLEND_SRC_ALPHA = 32971;
WebGL2RenderingContext.prototype.BLEND_SRC_RGB = 32969;
WebGL2RenderingContext.prototype.BLUE_BITS = 3412;
WebGL2RenderingContext.prototype.BOOL = 35670;
WebGL2RenderingContext.prototype.BOOL_VEC2 = 35671;
WebGL2RenderingContext.prototype.BOOL_VEC3 = 35672;
WebGL2RenderingContext.prototype.BOOL_VEC4 = 35673;
WebGL2RenderingContext.prototype.BROWSER_DEFAULT_WEBGL = 37444;
WebGL2RenderingContext.prototype.BUFFER_SIZE = 34660;
WebGL2RenderingContext.prototype.BUFFER_USAGE = 34661;
WebGL2RenderingContext.prototype.BYTE = 5120;
WebGL2RenderingContext.prototype.CCW = 2305;
WebGL2RenderingContext.prototype.CLAMP_TO_EDGE = 33071;
WebGL2RenderingContext.prototype.COLOR_ATTACHMENT0 = 36064;
WebGL2RenderingContext.prototype.COLOR_BUFFER_BIT = 16384;
WebGL2RenderingContext.prototype.COLOR_CLEAR_VALUE = 3106;
WebGL2RenderingContext.prototype.COLOR_WRITEMASK = 3107;
WebGL2RenderingContext.prototype.COMPILE_STATUS = 35713;
WebGL2RenderingContext.prototype.COMPRESSED_TEXTURE_FORMATS = 34467;
WebGL2RenderingContext.prototype.CONSTANT_ALPHA = 32771;
WebGL2RenderingContext.prototype.CONSTANT_COLOR = 32769;
WebGL2RenderingContext.prototype.CONTEXT_LOST_WEBGL = 37442;
WebGL2RenderingContext.prototype.CULL_FACE = 2884;
WebGL2RenderingContext.prototype.CULL_FACE_MODE = 2885;
WebGL2RenderingContext.prototype.CURRENT_PROGRAM = 35725;
WebGL2RenderingContext.prototype.CURRENT_VERTEX_ATTRIB = 34342;
WebGL2RenderingContext.prototype.CW = 2304;
WebGL2RenderingContext.prototype.DECR = 7683;
WebGL2RenderingContext.prototype.DECR_WRAP = 34056;
WebGL2RenderingContext.prototype.DELETE_STATUS = 35712;
WebGL2RenderingContext.prototype.DEPTH_ATTACHMENT = 36096;
WebGL2RenderingContext.prototype.DEPTH_BITS = 3414;
WebGL2RenderingContext.prototype.DEPTH_BUFFER_BIT = 256;
WebGL2RenderingContext.prototype.DEPTH_CLEAR_VALUE = 2931;
WebGL2RenderingContext.prototype.DEPTH_COMPONENT = 6402;
WebGL2RenderingContext.prototype.DEPTH_COMPONENT16 = 33189;
WebGL2RenderingContext.prototype.DEPTH_FUNC = 2932;
WebGL2RenderingContext.prototype.DEPTH_RANGE = 2928;
WebGL2RenderingContext.prototype.DEPTH_STENCIL = 34041;
WebGL2RenderingContext.prototype.DEPTH_STENCIL_ATTACHMENT = 33306;
WebGL2RenderingContext.prototype.DEPTH_TEST = 2929;
WebGL2RenderingContext.prototype.DEPTH_WRITEMASK = 2930;
WebGL2RenderingContext.prototype.DITHER = 3024;
WebGL2RenderingContext.prototype.DONT_CARE = 4352;
WebGL2RenderingContext.prototype.DST_ALPHA = 772;
WebGL2RenderingContext.prototype.DST_COLOR = 774;
WebGL2RenderingContext.prototype.DYNAMIC_DRAW = 35048;
WebGL2RenderingContext.prototype.ELEMENT_ARRAY_BUFFER = 34963;
WebGL2RenderingContext.prototype.ELEMENT_ARRAY_BUFFER_BINDING = 34965;
WebGL2RenderingContext.prototype.EQUAL = 514;
WebGL2RenderingContext.prototype.FASTEST = 4353;
WebGL2RenderingContext.prototype.FLOAT = 5126;
WebGL2RenderingContext.prototype.FLOAT_MAT2 = 35674;
WebGL2RenderingContext.prototype.FLOAT_MAT3 = 35675;
WebGL2RenderingContext.prototype.FLOAT_MAT4 = 35676;
WebGL2RenderingContext.prototype.FLOAT_VEC2 = 35664;
WebGL2RenderingContext.prototype.FLOAT_VEC3 = 35665;
WebGL2RenderingContext.prototype.FLOAT_VEC4 = 35666;
WebGL2RenderingContext.prototype.FRAGMENT_SHADER = 35632;
WebGL2RenderingContext.prototype.FRAMEBUFFER = 36160;
WebGL2RenderingContext.prototype.FRAMEBUFFER_ATTACHMENT_OBJECT_NAME = 36049;
WebGL2RenderingContext.prototype.FRAMEBUFFER_ATTACHMENT_OBJECT_TYPE = 36048;
WebGL2RenderingContext.prototype.FRAMEBUFFER_ATTACHMENT_TEXTURE_CUBE_MAP_FACE = 36051;
WebGL2RenderingContext.prototype.FRAMEBUFFER_ATTACHMENT_TEXTURE_LEVEL = 36050;
WebGL2RenderingContext.prototype.FRAMEBUFFER_BINDING = 36006;
WebGL2RenderingContext.prototype.FRAMEBUFFER_COMPLETE = 36053;
WebGL2RenderingContext.prototype.FRAMEBUFFER_INCOMPLETE_ATTACHMENT = 36054;
WebGL2RenderingContext.prototype.FRAMEBUFFER_INCOMPLETE_DIMENSIONS = 36057;
WebGL2RenderingContext.prototype.FRAMEBUFFER_INCOMPLETE_MISSING_ATTACHMENT = 36055;
WebGL2RenderingContext.prototype.FRAMEBUFFER_UNSUPPORTED = 36061;
WebGL2RenderingContext.prototype.FRONT = 1028;
WebGL2RenderingContext.prototype.FRONT_AND_BACK = 1032;
WebGL2RenderingContext.prototype.FRONT_FACE = 2886;
WebGL2RenderingContext.prototype.FUNC_ADD = 32774;
WebGL2RenderingContext.prototype.FUNC_REVERSE_SUBTRACT = 32779;
WebGL2RenderingContext.prototype.FUNC_SUBTRACT = 32778;
WebGL2RenderingContext.prototype.GENERATE_MIPMAP_HINT = 33170;
WebGL2RenderingContext.prototype.GEQUAL = 518;
WebGL2RenderingContext.prototype.GREATER = 516;
WebGL2RenderingContext.prototype.GREEN_BITS = 3411;
WebGL2RenderingContext.prototype.HIGH_FLOAT = 36338;
WebGL2RenderingContext.prototype.HIGH_INT = 36341;
WebGL2RenderingContext.prototype.IMPLEMENTATION_COLOR_READ_FORMAT = 35739;
WebGL2RenderingContext.prototype.IMPLEMENTATION_COLOR_READ_TYPE = 35738;
WebGL2RenderingContext.prototype.INCR = 7682;
WebGL2RenderingContext.prototype.INCR_WRAP = 34055;
WebGL2RenderingContext.prototype.INT = 5124;
WebGL2RenderingContext.prototype.INT_VEC2 = 35667;
WebGL2RenderingContext.prototype.INT_VEC3 = 35668;
WebGL2RenderingContext.prototype.INT_VEC4 = 35669;
WebGL2RenderingContext.prototype.INVALID_ENUM = 1280;
WebGL2RenderingContext.prototype.INVALID_FRAMEBUFFER_OPERATION = 1286;
WebGL2RenderingContext.prototype.INVALID_OPERATION = 1282;
WebGL2RenderingContext.prototype.INVALID_VALUE = 1281;
WebGL2RenderingContext.prototype.INVERT = 5386;
WebGL2RenderingContext.prototype.KEEP = 7680;
WebGL2RenderingContext.prototype.LEQUAL = 515;
WebGL2RenderingContext.prototype.LESS = 513;
WebGL2RenderingContext.prototype.LINEAR = 9729;
WebGL2RenderingContext.prototype.LINEAR_MIPMAP_LINEAR = 9987;
WebGL2RenderingContext.prototype.LINEAR_MIPMAP_NEAREST = 9985;
WebGL2RenderingContext.prototype.LINES = 1;
WebGL2RenderingContext.prototype.LINE_LOOP = 2;
WebGL2RenderingContext.prototype.LINE_STRIP = 3;
WebGL2RenderingContext.prototype.LINE_WIDTH = 2849;
WebGL2RenderingContext.prototype.LINK_STATUS = 35714;
WebGL2RenderingContext.prototype.LOW_FLOAT = 36336;
WebGL2RenderingContext.prototype.LOW_INT = 36339;
WebGL2RenderingContext.prototype.LUMINANCE = 6409;
WebGL2RenderingContext.prototype.LUMINANCE_ALPHA = 6410;
WebGL2RenderingContext.prototype.MAX_COMBINED_TEXTURE_IMAGE_UNITS = 35661;
WebGL2RenderingContext.prototype.MAX_CUBE_MAP_TEXTURE_SIZE = 34076;
WebGL2RenderingContext.prototype.MAX_FRAGMENT_UNIFORM_VECTORS = 36349;
WebGL2RenderingContext.prototype.MAX_RENDERBUFFER_SIZE = 34024;
WebGL2RenderingContext.prototype.MAX_TEXTURE_IMAGE_UNITS = 34930;
WebGL2RenderingContext.prototype.MAX_TEXTURE_SIZE = 3379;
WebGL2RenderingContext.prototype.MAX_VARYING_VECTORS = 36348;
WebGL2RenderingContext.prototype.MAX_VERTEX_ATTRIBS = 34921;
WebGL2RenderingContext.prototype.MAX_VERTEX_TEXTURE_IMAGE_UNITS = 35660;
WebGL2RenderingContext.prototype.MAX_VERTEX_UNIFORM_VECTORS = 36347;
WebGL2RenderingContext.prototype.MAX_VIEWPORT_DIMS = 3386;
WebGL2RenderingContext.prototype.MEDIUM_FLOAT = 36337;
WebGL2RenderingContext.prototype.MEDIUM_INT = 36340;
WebGL2RenderingContext.prototype.MIRRORED_REPEAT = 33648;
WebGL2RenderingContext.prototype.NEAREST = 9728;
WebGL2RenderingContext.prototype.NEAREST_MIPMAP_LINEAR = 9986;
WebGL2RenderingContext.prototype.NEAREST_MIPMAP_NEAREST = 9984;
WebGL2RenderingContext.prototype.NEVER = 512;
WebGL2RenderingContext.prototype.NICEST = 4354;
WebGL2RenderingContext.prototype.NONE = 0;
WebGL2RenderingContext.prototype.NOTEQUAL = 517;
WebGL2RenderingContext.prototype.NO_ERROR = 0;
WebGL2RenderingContext.prototype.ONE = 1;
WebGL2RenderingContext.prototype.ONE_MINUS_CONSTANT_ALPHA = 32772;
WebGL2RenderingContext.prototype.ONE_MINUS_CONSTANT_COLOR = 32770;
WebGL2RenderingContext.prototype.ONE_MINUS_DST_ALPHA = 773;
WebGL2RenderingContext.prototype.ONE_MINUS_DST_COLOR = 775;
WebGL2RenderingContext.prototype.ONE_MINUS_SRC_ALPHA = 771;
WebGL2RenderingContext.prototype.ONE_MINUS_SRC_COLOR = 769;
WebGL2RenderingContext.prototype.OUT_OF_MEMORY = 1285;
WebGL2RenderingContext.prototype.PACK_ALIGNMENT = 3333;
WebGL2RenderingContext.prototype.POINTS = 0;
WebGL2RenderingContext.prototype.POLYGON_OFFSET_FACTOR = 32824;
WebGL2RenderingContext.prototype.POLYGON_OFFSET_FILL = 32823;
WebGL2RenderingContext.prototype.POLYGON_OFFSET_UNITS = 10752;
WebGL2RenderingContext.prototype.RED_BITS = 3410;
WebGL2RenderingContext.prototype.RENDERBUFFER = 36161;
WebGL2RenderingContext.prototype.RENDERBUFFER_ALPHA_SIZE = 36179;
WebGL2RenderingContext.prototype.RENDERBUFFER_BINDING = 36007;
WebGL2RenderingContext.prototype.RENDERBUFFER_BLUE_SIZE = 36178;
WebGL2RenderingContext.prototype.RENDERBUFFER_DEPTH_SIZE = 36180;
WebGL2RenderingContext.prototype.RENDERBUFFER_GREEN_SIZE = 36177;
WebGL2RenderingContext.prototype.RENDERBUFFER_HEIGHT = 36163;
WebGL2RenderingContext.prototype.RENDERBUFFER_INTERNAL_FORMAT = 36164;
WebGL2RenderingContext.prototype.RENDERBUFFER_RED_SIZE = 36176;
WebGL2RenderingContext.prototype.RENDERBUFFER_STENCIL_SIZE = 36181;
WebGL2RenderingContext.prototype.RENDERBUFFER_WIDTH = 36162;
WebGL2RenderingContext.prototype.RENDERER = 7937;
WebGL2RenderingContext.prototype.REPEAT = 10497;
WebGL2RenderingContext.prototype.REPLACE = 7681;
WebGL2RenderingContext.prototype.RGB = 6407;
WebGL2RenderingContext.prototype.RGB5_A1 = 32855;
WebGL2RenderingContext.prototype.RGB8 = 32849;
WebGL2RenderingContext.prototype.RGB565 = 36194;
WebGL2RenderingContext.prototype.RGBA = 6408;
WebGL2RenderingContext.prototype.RGBA4 = 32854;
WebGL2RenderingContext.prototype.RGBA8 = 32856;
WebGL2RenderingContext.prototype.SAMPLER_2D = 35678;
WebGL2RenderingContext.prototype.SAMPLER_CUBE = 35680;
WebGL2RenderingContext.prototype.SAMPLES = 32937;
WebGL2RenderingContext.prototype.SAMPLE_ALPHA_TO_COVERAGE = 32926;
WebGL2RenderingContext.prototype.SAMPLE_BUFFERS = 32936;
WebGL2RenderingContext.prototype.SAMPLE_COVERAGE = 32928;
WebGL2RenderingContext.prototype.SAMPLE_COVERAGE_INVERT = 32939;
WebGL2RenderingContext.prototype.SAMPLE_COVERAGE_VALUE = 32938;
WebGL2RenderingContext.prototype.SCISSOR_BOX = 3088;
WebGL2RenderingContext.prototype.SCISSOR_TEST = 3089;
WebGL2RenderingContext.prototype.SHADER_TYPE = 35663;
WebGL2RenderingContext.prototype.SHADING_LANGUAGE_VERSION = 35724;
WebGL2RenderingContext.prototype.SHORT = 5122;
WebGL2RenderingContext.prototype.SRC_ALPHA = 770;
WebGL2RenderingContext.prototype.SRC_ALPHA_SATURATE = 776;
WebGL2RenderingContext.prototype.SRC_COLOR = 768;
WebGL2RenderingContext.prototype.STATIC_DRAW = 35044;
WebGL2RenderingContext.prototype.STENCIL_ATTACHMENT = 36128;
WebGL2RenderingContext.prototype.STENCIL_BACK_FAIL = 34817;
WebGL2RenderingContext.prototype.STENCIL_BACK_FUNC = 34816;
WebGL2RenderingContext.prototype.STENCIL_BACK_PASS_DEPTH_FAIL = 34818;
WebGL2RenderingContext.prototype.STENCIL_BACK_PASS_DEPTH_PASS = 34819;
WebGL2RenderingContext.prototype.STENCIL_BACK_REF = 36003;
WebGL2RenderingContext.prototype.STENCIL_BACK_VALUE_MASK = 36004;
WebGL2RenderingContext.prototype.STENCIL_BACK_WRITEMASK = 36005;
WebGL2RenderingContext.prototype.STENCIL_BITS = 3415;
WebGL2RenderingContext.prototype.STENCIL_BUFFER_BIT = 1024;
WebGL2RenderingContext.prototype.STENCIL_CLEAR_VALUE = 2961;
WebGL2RenderingContext.prototype.STENCIL_FAIL = 2964;
WebGL2RenderingContext.prototype.STENCIL_FUNC = 2962;
WebGL2RenderingContext.prototype.STENCIL_INDEX8 = 36168;
WebGL2RenderingContext.prototype.STENCIL_PASS_DEPTH_FAIL = 2965;
WebGL2RenderingContext.prototype.STENCIL_PASS_DEPTH_PASS = 2966;
WebGL2RenderingContext.prototype.STENCIL_REF = 2967;
WebGL2RenderingContext.prototype.STENCIL_TEST = 2960;
WebGL2RenderingContext.prototype.STENCIL_VALUE_MASK = 2963;
WebGL2RenderingContext.prototype.STENCIL_WRITEMASK = 2968;
WebGL2RenderingContext.prototype.STREAM_DRAW = 35040;
WebGL2RenderingContext.prototype.SUBPIXEL_BITS = 3408;
WebGL2RenderingContext.prototype.TEXTURE = 5890;
WebGL2RenderingContext.prototype.TEXTURE0 = 33984;
WebGL2RenderingContext.prototype.TEXTURE1 = 33985;
WebGL2RenderingContext.prototype.TEXTURE2 = 33986;
WebGL2RenderingContext.prototype.TEXTURE3 = 33987;
WebGL2RenderingContext.prototype.TEXTURE4 = 33988;
WebGL2RenderingContext.prototype.TEXTURE5 = 33989;
WebGL2RenderingContext.prototype.TEXTURE6 = 33990;
WebGL2RenderingContext.prototype.TEXTURE7 = 33991;
WebGL2RenderingContext.prototype.TEXTURE8 = 33992;
WebGL2RenderingContext.prototype.TEXTURE9 = 33993;
WebGL2RenderingContext.prototype.TEXTURE10 = 33994;
WebGL2RenderingContext.prototype.TEXTURE11 = 33995;
WebGL2RenderingContext.prototype.TEXTURE12 = 33996;
WebGL2RenderingContext.prototype.TEXTURE13 = 33997;
WebGL2RenderingContext.prototype.TEXTURE14 = 33998;
WebGL2RenderingContext.prototype.TEXTURE15 = 33999;
WebGL2RenderingContext.prototype.TEXTURE16 = 34000;
WebGL2RenderingContext.prototype.TEXTURE17 = 34001;
WebGL2RenderingContext.prototype.TEXTURE18 = 34002;
WebGL2RenderingContext.prototype.TEXTURE19 = 34003;
WebGL2RenderingContext.prototype.TEXTURE20 = 34004;
WebGL2RenderingContext.prototype.TEXTURE21 = 34005;
WebGL2RenderingContext.prototype.TEXTURE22 = 34006;
WebGL2RenderingContext.prototype.TEXTURE23 = 34007;
WebGL2RenderingContext.prototype.TEXTURE24 = 34008;
WebGL2RenderingContext.prototype.TEXTURE25 = 34009;
WebGL2RenderingContext.prototype.TEXTURE26 = 34010;
WebGL2RenderingContext.prototype.TEXTURE27 = 34011;
WebGL2RenderingContext.prototype.TEXTURE28 = 34012;
WebGL2RenderingContext.prototype.TEXTURE29 = 34013;
WebGL2RenderingContext.prototype.TEXTURE30 = 34014;
WebGL2RenderingContext.prototype.TEXTURE31 = 34015;
WebGL2RenderingContext.prototype.TEXTURE_2D = 3553;
WebGL2RenderingContext.prototype.TEXTURE_BINDING_2D = 32873;
WebGL2RenderingContext.prototype.TEXTURE_BINDING_CUBE_MAP = 34068;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP = 34067;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP_NEGATIVE_X = 34070;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP_NEGATIVE_Y = 34072;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP_NEGATIVE_Z = 34074;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP_POSITIVE_X = 34069;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP_POSITIVE_Y = 34071;
WebGL2RenderingContext.prototype.TEXTURE_CUBE_MAP_POSITIVE_Z = 34073;
WebGL2RenderingContext.prototype.TEXTURE_MAG_FILTER = 10240;
WebGL2RenderingContext.prototype.TEXTURE_MIN_FILTER = 10241;
WebGL2RenderingContext.prototype.TEXTURE_WRAP_S = 10242;
WebGL2RenderingContext.prototype.TEXTURE_WRAP_T = 10243;
WebGL2RenderingContext.prototype.TRIANGLES = 4;
WebGL2RenderingContext.prototype.TRIANGLE_FAN = 6;
WebGL2RenderingContext.prototype.TRIANGLE_STRIP = 5;
WebGL2RenderingContext.prototype.UNPACK_ALIGNMENT = 3317;
WebGL2RenderingContext.prototype.UNPACK_COLORSPACE_CONVERSION_WEBGL = 37443;
WebGL2RenderingContext.prototype.UNPACK_FLIP_Y_WEBGL = 37440;
WebGL2RenderingContext.prototype.UNPACK_PREMULTIPLY_ALPHA_WEBGL = 37441;
WebGL2RenderingContext.prototype.UNSIGNED_BYTE = 5121;
WebGL2RenderingContext.prototype.UNSIGNED_INT = 5125;
WebGL2RenderingContext.prototype.UNSIGNED_SHORT = 5123;
WebGL2RenderingContext.prototype.UNSIGNED_SHORT_4_4_4_4 = 32819;
WebGL2RenderingContext.prototype.UNSIGNED_SHORT_5_5_5_1 = 32820;
WebGL2RenderingContext.prototype.UNSIGNED_SHORT_5_6_5 = 33635;
WebGL2RenderingContext.prototype.VALIDATE_STATUS = 35715;
WebGL2RenderingContext.prototype.VENDOR = 7936;
WebGL2RenderingContext.prototype.VERSION = 7938;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_BUFFER_BINDING = 34975;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_ENABLED = 34338;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_NORMALIZED = 34922;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_POINTER = 34373;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_SIZE = 34339;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_STRIDE = 34340;
WebGL2RenderingContext.prototype.VERTEX_ATTRIB_ARRAY_TYPE = 34341;
WebGL2RenderingContext.prototype.VERTEX_SHADER = 35633;
WebGL2RenderingContext.prototype.VIEWPORT = 2978;
WebGL2RenderingContext.prototype.ZERO = 0;

WebGL2RenderingContext.prototype.getParameter = function getParameter() {
};
WebGL2RenderingContext.prototype.createBuffer = function createBuffer() {
    // debugger;
    return {};
};
c_vm.safefunction(WebGL2RenderingContext.prototype.createBuffer);

WebGL2RenderingContext.prototype.bindBuffer = function bindBuffer(target, buffer) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.bindBuffer);

WebGL2RenderingContext.prototype.bufferData = function bufferData(target, size, usage) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.bufferData);

WebGL2RenderingContext.prototype.createProgram = function createProgram() {
    // debugger;
    return {};
};
c_vm.safefunction(WebGL2RenderingContext.prototype.createProgram);

WebGL2RenderingContext.prototype.createShader = function createShader(type) {
    // debugger;
    return {};
};
c_vm.safefunction(WebGL2RenderingContext.prototype.createShader);

WebGL2RenderingContext.prototype.shaderSource = function shaderSource(shader, source) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.shaderSource);


WebGL2RenderingContext.prototype.compileShader = function compileShader(shader) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.compileShader);

WebGL2RenderingContext.prototype.attachShader = function attachShader(program, shader) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.attachShader);

WebGL2RenderingContext.prototype.linkProgram = function linkProgram(program) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.linkProgram);

WebGL2RenderingContext.prototype.useProgram = function useProgram(program) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.useProgram);

WebGL2RenderingContext.prototype.getAttribLocation = function getAttribLocation(program, name) {
    // debugger;
    return 0;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.getAttribLocation);

WebGL2RenderingContext.prototype.getUniformLocation = function getUniformLocation(program, name) {
    // debugger;
    return {};
};
c_vm.safefunction(WebGL2RenderingContext.prototype.getUniformLocation);

WebGL2RenderingContext.prototype.enableVertexAttribArray = function enableVertexAttribArray(index) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.enableVertexAttribArray);

WebGL2RenderingContext.prototype.vertexAttribPointer = function vertexAttribPointer(index, size, type, normalized, stride, offset) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.vertexAttribPointer);

WebGL2RenderingContext.prototype.uniform2f = function uniform2f(x, x1, x2) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.uniform2f);

WebGL2RenderingContext.prototype.drawArrays = function drawArrays(mode, first, count) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.drawArrays);


WebGL2RenderingContext.prototype.readPixels = function readPixels(x, y, width, height, format, type, pixels, dstOffset) {
    // debugger;
};
c_vm.safefunction(WebGL2RenderingContext.prototype.readPixels);


WebGL2RenderingContext.prototype.getSupportedExtensions = function getSupportedExtensions() {
    return ['EXT_clip_control', 'EXT_color_buffer_float', 'EXT_color_buffer_half_float', 'EXT_conservative_depth', 'EXT_depth_clamp', 'EXT_disjoint_timer_query_webgl2', 'EXT_float_blend', 'EXT_polygon_offset_clamp', 'EXT_render_snorm', 'EXT_texture_compression_bptc', 'EXT_texture_compression_rgtc', 'EXT_texture_filter_anisotropic', 'EXT_texture_mirror_clamp_to_edge', 'EXT_texture_norm16', 'KHR_parallel_shader_compile', 'NV_shader_noperspective_interpolation', 'OES_draw_buffers_indexed', 'OES_sample_variables', 'OES_shader_multisample_interpolation', 'OES_texture_float_linear', 'WEBGL_blend_func_extended', 'WEBGL_clip_cull_distance', 'WEBGL_compressed_texture_astc', 'WEBGL_compressed_texture_etc', 'WEBGL_compressed_texture_etc1', 'WEBGL_compressed_texture_pvrtc', 'WEBGL_compressed_texture_s3tc', 'WEBGL_compressed_texture_s3tc_srgb', 'WEBGL_debug_renderer_info', 'WEBGL_debug_shaders', 'WEBGL_lose_context', 'WEBGL_multi_draw', 'WEBGL_polygon_mode', 'WEBGL_provoking_vertex', 'WEBGL_render_shared_exponent', 'WEBGL_stencil_texturing'];
};
c_vm.safefunction(WebGL2RenderingContext.prototype.readPixels);


WebGL2RenderingContext.prototype.getContextAttributes = function getContextAttributes() {
    return {
        "alpha": true, "antialias": true, "depth": true, "desynchronized": false,
        "failIfMajorPerformanceCaveat": false, "powerPreference": "default", "premultipliedAlpha": true,
        "preserveDrawingBuffer": false, "stencil": false, "xrCompatible": false
    };
};
c_vm.safefunction(WebGL2RenderingContext.prototype.getContextAttributes);
WebGL2RenderingContext.prototype.getShaderPrecisionFormat = function getShaderPrecisionFormat(x1, x2) {
    if (x1 === 35633 && x2 === 36338) {
        return {rangeMin: 127, rangeMax: 127, precision: 23};
    } else if (x1 === 35633 && x2 === 36337) {
        return {rangeMin: 127, rangeMax: 127, precision: 23};
    } else if (x1 === 35633 && x2 === 36336) {
        return {rangeMin: 127, rangeMax: 127, precision: 23};
    } else if (x1 === 35632 && x2 === 36338) {
        return {rangeMin: 127, rangeMax: 127, precision: 23};
    } else if (x1 === 35632 && x2 === 36337) {
        return {rangeMin: 127, rangeMax: 127, precision: 23};
    } else if (x1 === 35632 && x2 === 36336) {
        return {rangeMin: 127, rangeMax: 127, precision: 23};
    } else if (x1 === 35633 && x2 === 36341) {
        return {rangeMin: 31, rangeMax: 30, precision: 0};
    } else if (x1 === 35633 && x2 === 36340) {
        return {rangeMin: 31, rangeMax: 30, precision: 0};
    } else if (x1 === 35633 && x2 === 36339) {
        return {rangeMin: 31, rangeMax: 30, precision: 0};
    } else if (x1 === 35632 && x2 === 36341) {
        return {rangeMin: 31, rangeMax: 30, precision: 0};
    } else if (x1 === 35632 && x2 === 36340) {
        return {rangeMin: 31, rangeMax: 30, precision: 0};
    } else if (x1 === 35632 && x2 === 36339) {
        return {rangeMin: 31, rangeMax: 30, precision: 0};
    }
};
c_vm.safefunction(WebGL2RenderingContext.prototype.getShaderPrecisionFormat);
WebGL2RenderingContext.prototype.getExtension = function getExtension(name) {
    switch (name) {
        case "WEBGL_debug_renderer_info":
            return {UNMASKED_RENDERER_WEBGL: 37446, UNMASKED_VENDOR_WEBGL: 37445};
        case 'EXT_texture_filter_anisotropic':
            return {MAX_TEXTURE_MAX_ANISOTROPY_EXT: 34047, TEXTURE_MAX_ANISOTROPY_EXT: 34046};
        default:
            return null;
    }
};
c_vm.safefunction(WebGL2RenderingContext.prototype.getExtension);


c_vm.memory.htmlelements["webGL2RenderingContext"] = function (canvas_) {
    var webGL2RenderingContext = new (function () {
    });
    webGL2RenderingContext.canvas = canvas_;

    webGL2RenderingContext.getParameter = function getParameter(x) {
        var parameterObj = {
            33902: [1, 1], 33901: [1, 1024], 3413: 8, 3412: 8, 3414: 24,
            3411: 8, 35661: 32, 34076: 16384, 36349: 1024, 34024: 16384, 34930: 16,
            3379: 16384, 36348: 30, 34921: 16, 35660: 16, 36347: 4096, 3386: [32767, 32767],
            3410: 8, 7937: 'WebKit WebGL', 35724: 'WebGL GLSL ES 3.00 (OpenGL ES GLSL ES 3.0 Chromium)',
            3415: 0, 7936: 'WebKit', 7938: 'WebGL 2.0 (OpenGL ES 3.0 Chromium)', 37445: 'Google Inc. (Apple)',
            37446: 'ANGLE (Apple, ANGLE Metal Renderer: Apple M2 Pro, Unspecified Version)', 34047: 16
        }
        return parameterObj[x + ""];
    };
    c_vm.safefunction(webGL2RenderingContext.getParameter);
    /////////////////////////////////////////////
    /////////////////////////////////////////////
    webGL2RenderingContext.__proto__ = WebGL2RenderingContext.prototype;
    return c_vm.proxy(webGL2RenderingContext);
};


CanvasRenderingContext2D = function CanvasRenderingContext2D() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(CanvasRenderingContext2D);

Object.defineProperties(CanvasRenderingContext2D.prototype, {
    [Symbol.toStringTag]: {
        value: "CanvasRenderingContext2D",
        configurable: true
    }
});
CanvasRenderingContext2D.prototype.rect = function rect(x, y, width, height) {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.rect);
CanvasRenderingContext2D.prototype.isPointInPath = function isPointInPath() {
    return false;
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.isPointInPath);
CanvasRenderingContext2D.prototype.fillRect = function fillRect(x, y, width, height) {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.fillRect);
CanvasRenderingContext2D.prototype.fillText = function fillText(text, x, y, maxWidth) {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.fillText);
CanvasRenderingContext2D.prototype.beginPath = function beginPath() {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.beginPath);
CanvasRenderingContext2D.prototype.arc = function arc(x, y, radius, startAngle, endAngle, anticlockwise) {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.arc);
CanvasRenderingContext2D.prototype.closePath = function closePath() {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.closePath);
CanvasRenderingContext2D.prototype.fill = function fill() {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.fill);
CanvasRenderingContext2D.prototype.putImageData = function putImageData(imagedata, dx, dy, dirtyX, dirtyY, dirtyWidth, dirtyHeight) {
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.putImageData);
CanvasRenderingContext2D.prototype.createImageData = function createImageData(width, height) {
    // debugger;
    return {
        "data": {
            set: function (x) {
            }
        }
    };
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.createImageData);
CanvasRenderingContext2D.prototype.getImageData = function getImageData(sx, sy, sw, sh) {
    // debugger;
    return {"width": 4, "height": 4};
};
c_vm.safefunction(CanvasRenderingContext2D.prototype.getImageData);
CanvasRenderingContext2D.prototype.measureText = function measureText(text) {
    // debugger;
    switch (this.font) {
        case '72px monospace':
            return {
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389,
                alphabeticBaseline: -0,
                fontBoundingBoxAscent: 62,
                fontBoundingBoxDescent: 10,
                hangingBaseline: 49.599998474121094,
                ideographicBaseline: -10,
                width: 396
            };
        case '72px sans-serif':
            return {
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625,
                alphabeticBaseline: -0,
                fontBoundingBoxAscent: 76,
                fontBoundingBoxDescent: 19,
                hangingBaseline: 60.79999923706055,
                ideographicBaseline: -19,
                width: 597.19921875
            };
        case '72px serif':
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389,
                alphabeticBaseline: -0,
                fontBoundingBoxAscent: 62,
                fontBoundingBoxDescent: 10,
                hangingBaseline: 49.599998474121094,
                ideographicBaseline: -10
            }
        case "72px ARNOPRO, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ARNOPRO, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px ARNOPRO, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AVENIRLTPro, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AVENIRLTPro, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px AVENIRLTPro, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AgencyFB, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AgencyFB, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px AgencyFB, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AparajitaMT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AparajitaMT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px AparajitaMT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ArabicTypesetting, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ArabicTypesetting, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px ArabicTypesetting, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ArialUnicodeMS, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ArialUnicodeMS, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px ArialUnicodeMS, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AvantGardeBkBT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px AvantGardeBkBT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px AvantGardeBkBT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px BankGothicMdBT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px BankGothicMdBT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px BankGothicMdBT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Batang, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Batang, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Batang, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Bauhaus93, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Bauhaus93, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Bauhaus93, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px BiomeMT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px BiomeMT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px BiomeMT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px BitstreamVeraSansMono, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px BitstreamVeraSansMono, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px BitstreamVeraSansMono, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Calibri, monospace":
            return {
                width: 509.6953125,
                actualBoundingBoxAscent: 49,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 506.171875
            };
        case "72px Calibri, sans-serif":
            return {
                width: 509.6953125,
                actualBoundingBoxAscent: 49,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 506.171875
            };
        case "72px Calibri, serif":
            return {
                width: 509.6953125,
                actualBoundingBoxAscent: 49,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 506.171875
            };
        case "72px Century, monospace":
            return {
                width: 580.18359375,
                actualBoundingBoxAscent: 53,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -3,
                actualBoundingBoxRight: 579.5078125
            };
        case "72px Century, sans-serif":
            return {
                width: 580.18359375,
                actualBoundingBoxAscent: 53,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -3,
                actualBoundingBoxRight: 579.5078125
            };
        case "72px Century, serif":
            return {
                width: 580.18359375,
                actualBoundingBoxAscent: 53,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -3,
                actualBoundingBoxRight: 579.5078125
            };
        case "72px CenturyGothic, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px CenturyGothic, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px CenturyGothic, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Clarendon, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Clarendon, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Clarendon, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px EUROSTILE, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px EUROSTILE, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px EUROSTILE, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px EdwardianScript, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px EdwardianScript, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px EdwardianScript, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px FranklinGothic, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px FranklinGothic, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px FranklinGothic, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px FuturaBkBT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px FuturaBkBT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px FuturaBkBT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px FuturaMdBT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px FuturaMdBT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px FuturaMdBT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        // case "72px GOTHAM, monospace":return {width: 604.5838623046875, actualBoundingBoxAscent: 53, actualBoundingBoxDescent: 0, actualBoundingBoxLeft: -5, actualBoundingBoxRight: 599.6478881835938};
        // case "72px GOTHAM, sans-serif":return {width: 604.5838623046875, actualBoundingBoxAscent: 53, actualBoundingBoxDescent: 0, actualBoundingBoxLeft: -5, actualBoundingBoxRight: 599.6478881835938};
        // case "72px GOTHAM, serif":return {width: 604.5838623046875, actualBoundingBoxAscent: 53, actualBoundingBoxDescent: 0, actualBoundingBoxLeft: -5, actualBoundingBoxRight: 599.6478881835938};
        case "72px GOTHAM, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px GOTHAM, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px GOTHAM, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };

        case "72px GillSans, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px GillSans, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px GillSans, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px GishaMT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px GishaMT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px GishaMT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px HELV, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px HELV, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px HELV, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Haettenschweiler, monospace":
            return {
                width: 351.140625,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 351.1875
            };
        case "72px Haettenschweiler, sans-serif":
            return {
                width: 351.140625,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 351.1875
            };
        case "72px Haettenschweiler, serif":
            return {
                width: 351.140625,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 351.1875
            };
        case "72px HelveticaNeue, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px HelveticaNeue, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px HelveticaNeue, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px HighTower, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px HighTower, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px HighTower, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Humanst521BT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Humanst521BT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Humanst521BT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Impacted, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Impacted, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Impacted, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px JuiceIT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px JuiceIT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px JuiceIT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px KokilaMT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px KokilaMT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px KokilaMT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Leelawadee, monospace":
            return {
                width: 550.86328125,
                actualBoundingBoxAscent: 53,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 551.6171875
            };
        case "72px Leelawadee, sans-serif":
            return {
                width: 550.86328125,
                actualBoundingBoxAscent: 53,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 551.6171875
            };
        case "72px Leelawadee, serif":
            return {
                width: 550.86328125,
                actualBoundingBoxAscent: 53,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 551.6171875
            };
        case "72px LetterGothic, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LetterGothic, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px LetterGothic, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LevenimMT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LevenimMT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px LevenimMT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LucidaBright, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LucidaBright, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px LucidaBright, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LucidaSans, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px LucidaSans, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px LucidaSans, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSMincho, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSMincho, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MSMincho, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSOutlook, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSOutlook, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MSOutlook, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSReferenceSpecialty, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSReferenceSpecialty, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MSReferenceSpecialty, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSUIGothic, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MSUIGothic, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MSUIGothic, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MTExtra, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MTExtra, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MTExtra, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MYRIADPRO, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MYRIADPRO, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MYRIADPRO, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Marlett, monospace":
            return {
                width: 792,
                actualBoundingBoxAscent: 63,
                actualBoundingBoxDescent: -9,
                actualBoundingBoxLeft: -16,
                actualBoundingBoxRight: 770
            };
        case "72px Marlett, sans-serif":
            return {
                width: 792,
                actualBoundingBoxAscent: 63,
                actualBoundingBoxDescent: -9,
                actualBoundingBoxLeft: -16,
                actualBoundingBoxRight: 770
            };
        case "72px Marlett, serif":
            return {
                width: 792,
                actualBoundingBoxAscent: 63,
                actualBoundingBoxDescent: -9,
                actualBoundingBoxLeft: -16,
                actualBoundingBoxRight: 770
            };
        case "72px MeiryoUI, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MeiryoUI, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MeiryoUI, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MicrosoftUighur, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MicrosoftUighur, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MicrosoftUighur, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MinionPro, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MinionPro, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MinionPro, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MonotypeCorsiva, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px MonotypeCorsiva, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px MonotypeCorsiva, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px PMingLiU, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px PMingLiU, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px PMingLiU, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Pristina, monospace":
            return {
                width: 411.43359375,
                actualBoundingBoxAscent: 59,
                actualBoundingBoxDescent: 2,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 415.7578125
            };
        case "72px Pristina, sans-serif":
            return {
                width: 411.43359375,
                actualBoundingBoxAscent: 59,
                actualBoundingBoxDescent: 2,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 415.7578125
            };
        case "72px Pristina, serif":
            return {
                width: 411.43359375,
                actualBoundingBoxAscent: 59,
                actualBoundingBoxDescent: 2,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 415.7578125
            };
        case "72px SCRIPTINA, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px SCRIPTINA, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px SCRIPTINA, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px SegoeUILight, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px SegoeUILight, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px SegoeUILight, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Serifa, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Serifa, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Serifa, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px SimHei, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 50,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 381
            };
        case "72px SimHei, sans-serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 50,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 381
            };
        case "72px SimHei, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 50,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 381
            };
        case "72px SmallFonts, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px SmallFonts, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px SmallFonts, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Staccato222BT, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Staccato222BT, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Staccato222BT, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px TRAJANPRO, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px TRAJANPRO, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px TRAJANPRO, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px UniversCE55Medium, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px UniversCE55Medium, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px UniversCE55Medium, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Vrinda, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px Vrinda, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px Vrinda, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ZWAdobeF, monospace":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
        case "72px ZWAdobeF, sans-serif":
            return {
                width: 597.19921875,
                actualBoundingBoxAscent: 58,
                actualBoundingBoxDescent: 0,
                actualBoundingBoxLeft: -5,
                actualBoundingBoxRight: 593.0390625
            };
        case "72px ZWAdobeF, serif":
            return {
                width: 396,
                actualBoundingBoxAscent: 51,
                actualBoundingBoxDescent: -1,
                actualBoundingBoxLeft: 0,
                actualBoundingBoxRight: 389
            };
    }
    // debugger;
    return {
        actualBoundingBoxAscent: 51,
        actualBoundingBoxDescent: -1,
        actualBoundingBoxLeft: 0,
        actualBoundingBoxRight: 389,
        alphabeticBaseline: -0,
        fontBoundingBoxAscent: 62,
        fontBoundingBoxDescent: 10,
        hangingBaseline: 49.599998474121094,
        ideographicBaseline: -10,
        width: 396
    };

};
c_vm.safefunction(CanvasRenderingContext2D.prototype.measureText);

c_vm.memory.htmlelements["canvasRenderingContext2D"] = function (canvas_) {
    var canvasRenderingContext2D = new (function () {
    });
    canvasRenderingContext2D.canvas = canvas_;
    canvasRenderingContext2D.__proto__ = CanvasRenderingContext2D.prototype;
    return c_vm.proxy(canvasRenderingContext2D);
};

HTMLCanvasElement = function HTMLCanvasElement() {
    throw TypeError("Illegal constructor");
};
c_vm.safefunction(HTMLCanvasElement);

Object.defineProperties(HTMLCanvasElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLCanvasElement",
        configurable: true
    }
});

HTMLCanvasElement.prototype.getContext = function getContext(contextType, contextAttributes) {
    switch (contextType) {
        case "2d":
            return c_vm.memory.htmlelements["canvasRenderingContext2D"](this);
        case "webgl":
        case "experimental-webgl":
            debugger;
            return c_vm.memory.htmlelements["webGLRenderingContext"](this);
        case "webgl2":

            return c_vm.memory.htmlelements["webGL2RenderingContext"](this)

        case "experimental-webgl2":
            // WebGL2RenderingContext 为"webgl2" 和"experimental-webgl2",
            return null;
        default:
            return null;

    }
};
c_vm.safefunction(HTMLCanvasElement.prototype.getContext);

HTMLCanvasElement.prototype.toDataURL = function toDataURL(type_, encoderOptions) {
    if (type_ === "image/webp") {
        return "data:image/webp;base64,FAKE_WEBP_BASE64_DATA==";
    }
    c_vm.memory.canvas.count++
    if (c_vm.memory.canvas.count === 1) {
        return c_vm.memory.canvas.fingerPrint[0]
    } else if (c_vm.memory.canvas.count === 2) {
        return c_vm.memory.canvas.fingerPrint[1]
    } else if (c_vm.memory.canvas.count === 3) {
        return c_vm.memory.canvas.fingerPrint[2]
    } else if (c_vm.memory.canvas.count === 4) {
        return c_vm.memory.canvas.fingerPrint[4]
    } else {
        return "data:image/png;base64,default_fake_base64";
    }
    // let fingerPrint = c_vm.memory.canvas.fingerPrint[c_vm.memory.canvas.count];
    // c_vm.memory.canvas.count++
    // return fingerPrint
};
c_vm.safefunction(HTMLCanvasElement.prototype.toDataURL);

c_vm.memory.htmlelements["canvas"] = function () {
    var canvas = new (function () {
    });
    /////////////////////////////////////////////
    canvas.style = c_vm.memory.htmlelements["style"]();
    /////////////////////////////////////////////
    canvas.__proto__ = HTMLCanvasElement.prototype;
    return c_vm.proxy(canvas);
};


HTMLHeadElement = function HTMLHeadElement() {
    throw TypeError("Illegal constructor")
};
c_vm.safefunction(HTMLHeadElement);

Object.defineProperties(HTMLHeadElement.prototype, {
    [Symbol.toStringTag]: {
        value: "HTMLHeadElement",
        configurable: true
    }
});

c_vm.memory.htmlelements["htmlHeadElement"] = function () {
    var htmlHeadElement = new (function () {
    });
    /////////////////////////////////////////////
    /////////////////////////////////////////////
    htmlHeadElement.__proto__ = HTMLHeadElement.prototype;
    HTMLHeadElement.prototype.__proto__ = HTMLElement.prototype;
    HTMLElement.prototype.__proto__ = Element.prototype;
    return htmlHeadElement;   //暂时先不代理这个对象
}
c_vm.memory.temphtmScriptChildren = [
    {"src": "https://analytics.tiktok.com/i18n/pixel/static/identify_ecbed230.js", tagName: "SCRIPT"},
    {"src": "https://www.securitytrfx.com/js/va/va_v_new_ibe_3.10.js", tagName: "SCRIPT"},
    {"src": "https://analytics.tiktok.com/i18n/pixel/static/main.MTc3NWUxZTAxMA.js", tagName: "SCRIPT"},
    {"src": "https://www.googletagmanager.com/dclk/ns/v1.js", tagName: "SCRIPT"},
    {"src": "https://book.virginaustralia.com/dx/VADX/", tagName: "SCRIPT"},
    {"src": "https://cdn.quantummetric.com/qscripts/quantum-sabredx.js", tagName: "SCRIPT"},
    {
        "src": "https://www.googletagmanager.com/gtag/js?id=DC-937…104684211~105087538~105087540~105103161~105103163",
        tagName: "SCRIPT"
    },
    {
        "src": "https://www.googletagmanager.com/gtag/js?id=AW-736…104684211~105087538~105087540~105103161~105103163",
        tagName: "SCRIPT"
    },
    {
        "src": "https://www.googletagmanager.com/gtag/js?id=AW-105…104684211~105087538~105087540~105103161~105103163",
        tagName: "SCRIPT"
    },
    {"src": "https://p.teads.tv/teads-fellow.js", tagName: "SCRIPT"},
    {tagName: "SCRIPT"}, {tagName: "SCRIPT"}, {tagName: "SCRIPT"}, {tagName: "SCRIPT"}, {tagName: "SCRIPT"}, {tagName: "SCRIPT"},
    {src: "ha", tagName: "SCRIPT"}, {src: "ha", tagName: "SCRIPT"}, {src: "ha", tagName: "SCRIPT"}, {
        src: "ha",
        tagName: "SCRIPT"
    }, {src: "ha", tagName: "SCRIPT"},

]
c_vm.memory.HTMLCollection.temphtmChildren = {};
for (let index = 0; index < c_vm.memory.temphtmScriptChildren.length; index++) {
    c_vm.memory.HTMLCollection.temphtmChildren[index] = c_vm.memory.temphtmScriptChildren[index];
}
c_vm.memory.HTMLCollection.temphtmChildren.__proto__ = HTMLCollection.prototype;


c_vm.memory.tempHeadScriptChildren =
    [
        {
            "src": "https://track.adform.net/Serving/TrackPoint/?pm=1914769&ADFPageName=www.aireuropa.com%2Fot%2Fen%2Fhome&ADFdivider=%7C&ord=158954339917&ADFtpmode=2&itm=eyJpdG1zIjpbeyJwbm0iOiJ1bmRlZmluZWQtdW5kZWZpbmVkLXVuZGVmaW5lZC11bmRlZmluZWQiLCJzdjEiOiJIb21lLUhvbWUgRGlnaXRhbFgiLCJzdjIiOiJ1bmRlZmluZWQifV19&loc=https%3A%2F%2Fwww.aireuropa.com%2Fot%2Fen%2Fhome&Set1=zh-CN%7Czh-CN%7C2560x1440%7C24",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://track.adform.net/serving/scripts/trackpoint/async/",
            "tagName": "SCRIPT"
        },
        {
            "src": "//fxj6.aireuropa.com/ACO8622.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://static.ads-twitter.com/uwt.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://bat.bing.com/bat.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://beacon.riskified.com?shop=www.aireuropa.com&sid=81503b6d-827e-4c38-a647-2d69a482a07e&v=1765521728052",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://connect.facebook.net/signals/config/1621594988161527?v=2.9.247&r=stable&domain=www.aireuropa.com&hme=17590b9a2e1b26755cdc9ecb401f9f46bca979d3ccce95d786db0936167af731&ex_m=94%2C156%2C134%2C20%2C67%2C68%2C127%2C63%2C43%2C128%2C72%2C62%2C10%2C141%2C80%2C15%2C93%2C28%2C122%2C115%2C70%2C73%2C121%2C138%2C102%2C143%2C7%2C3%2C4%2C6%2C5%2C2%2C81%2C91%2C144%2C224%2C167%2C57%2C226%2C227%2C50%2C183%2C27%2C69%2C232%2C231%2C170%2C30%2C56%2C9%2C59%2C87%2C88%2C89%2C95%2C118%2C29%2C26%2C120%2C117%2C116%2C135%2C71%2C137%2C136%2C45%2C55%2C111%2C14%2C140%2C40%2C213%2C215%2C177%2C23%2C24%2C25%2C17%2C18%2C39%2C35%2C37%2C36%2C76%2C82%2C86%2C100%2C126%2C129%2C41%2C101%2C21%2C19%2C107%2C64%2C33%2C131%2C130%2C132%2C123%2C22%2C32%2C54%2C99%2C139%2C65%2C16%2C133%2C104%2C31%2C193%2C163%2C284%2C211%2C154%2C196%2C189%2C164%2C97%2C119%2C75%2C109%2C49%2C44%2C103%2C42%2C108%2C114%2C53%2C60%2C113%2C48%2C51%2C47%2C90%2C142%2C0%2C112%2C13%2C110%2C11%2C1%2C52%2C83%2C58%2C61%2C106%2C79%2C78%2C145%2C146%2C84%2C85%2C8%2C92%2C46%2C124%2C77%2C74%2C66%2C105%2C96%2C38%2C125%2C34%2C98%2C12%2C147",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://connect.facebook.net/en_US/fbevents.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://cdn.quantummetric.com/qscripts/quantum-aireuropa.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.googletagmanager.com/gtag/js?id=G-G13VWM48QC&cx=c&gtm=4e5ca1",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.googletagmanager.com/gtag/js?id=G-3FP4QGJ6VF&cx=c&gtm=4e5ca1",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.googletagmanager.com/gtag/js?id=AW-998141206&cx=c&gtm=4e5ca1",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.googletagmanager.com/gtag/js?id=DC-13731871&cx=c&gtm=4e5ca1",
            "tagName": "SCRIPT"
        },
        {
            "src": "//fxj6.aireuropa.com/mnM552.js?2",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.googletagmanager.com/gtm.js?id=GTM-MNJZCFD",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://privacy.aireuropa.com/aireuropa/prodx/serverComponent.php?namespace=Bootstrapper&staticJsPath=/aireuropa/prodx/code/&publishedOn=Wed Dec 10 12:42:22 GMT 2025&ClientID=2683&PageID=https%3A%2F%2Fwww.aireuropa.com%2Fot%2Fen%2Fhome&custDomain=privacy.aireuropa.com",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://privacy.aireuropa.com/aireuropa/prodx/Bootstrap.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.aireuropa.com/env.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.aireuropa.com/akam/13/127848cd",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://googleads.g.doubleclick.net/pagead/viewthroughconversion/998141206/?random=1765521727319&cv=11&fst=1765521727319&bg=ffffff&guid=ON&async=1&en=gtag.config&gtm=45be5ca1v871677767z8812970759za20gzb812970759zd812970759xec&gcd=13t3t3t3t5l1&dma=0&tag_exp=102015666~103116026~103200004~104527907~104528501~104684208~104684211~105391253~115583767~115938465~115938468~116184927~116184929~116217636~116217638~116251938~116251940&u_w=2560&u_h=1440&url=https%3A%2F%2Fwww.aireuropa.com%2Fot%2Fen%2Fhome&frm=0&tiba=Air%20Europa%20Official%20Website%20%7C%20Best%20offers&hn=www.googleadservices.com&npa=0&pscdl=noapi&auid=1293420314.1765346189&uaa=x86&uab=64&uafvl=Chromium%3B134.0.6998.89%7CNot%253AA-Brand%3B24.0.0.0%7CGoogle%2520Chrome%3B134.0.6998.89&uamb=0&uam=&uap=Windows&uapv=15.0.0&uaw=0&_tu=CA&data=event%3Dgtag.config&rfmt=3&fmt=4",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://googleads.g.doubleclick.net/pagead/viewthroughconversion/998141206/?random=1765521728968&cv=11&fst=1765521728968&bg=ffffff&guid=ON&async=1&gtm=45be5ca1v871677767z8812970759za20gzb812970759zd812970759xea&gcd=13t3t3t3t5l1&dma=0&tag_exp=102015666~103116026~103200004~104527907~104528501~104684208~104684211~105391253~115583767~115938465~115938468~116184927~116184929~116217636~116217638~116251938~116251940&u_w=2560&u_h=1440&url=https%3A%2F%2Fwww.aireuropa.com%2Fot%2Fen%2Fhome&frm=0&tiba=Air%20Europa%20Official%20Website%20%7C%20Best%20offers&hn=www.googleadservices.com&npa=0&pscdl=noapi&auid=1293420314.1765346189&uaa=x86&uab=64&uafvl=Chromium%3B134.0.6998.89%7CNot%253AA-Brand%3B24.0.0.0%7CGoogle%2520Chrome%3B134.0.6998.89&uamb=0&uam=&uap=Windows&uapv=15.0.0&uaw=0&_tu=CA&data=ads_data_redaction%3Dtrue&rfmt=3&fmt=4",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://bat.bing.com/p/action/4007978.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://siteintercept.qualtrics.com/dxjsmodule/11.c331591598597e4e3e65.chunk.js?Q_CLIENTVERSION=2.40.0&Q_CLIENTTYPE=web&Q_BRANDID=www.aireuropa.com",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://siteintercept.qualtrics.com/dxjsmodule/7.22a8f8e4f6c751d8767a.chunk.js?Q_CLIENTVERSION=2.40.0&Q_CLIENTTYPE=web&Q_BRANDID=www.aireuropa.com",
            "tagName": "SCRIPT"
        }
    ]
c_vm.memory.HTMLCollection.tempHeadChildren = {};
for (let index = 0; index < c_vm.memory.tempHeadScriptChildren.length; index++) {
    c_vm.memory.HTMLCollection.tempHeadChildren[index] = c_vm.memory.tempHeadScriptChildren[index];
}
c_vm.memory.HTMLCollection.tempHeadChildren.__proto__ = HTMLCollection.prototype;

c_vm.memory.tempBodyScriptChildren =
    [
        {
            "src": "https://aacdn.nagich.com/assets/scripts/classManager.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.aireuropa.com/assets/js/polyfills-QQJPLD5Z.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.aireuropa.com/assets/js/main-ZY22RXQN.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://www.aireuropa.com/uh4kCKPGg9B1KILtfA/w1YSGQ5wc9fO4XmOai/DTFTQwE/alVb/H3QgOhY",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://try.abtasty.com/fa26c288854c30d1e495306ca5b26561.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "//static.criteo.net/js/ld/ld.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://aacdn.nagich.com/core/4.5.11/accessibility.js",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://fxj6.aireuropa.com/col455a/-/206361040?fra=0&pageContent=HOMD&device=Desktop&pageCategory=Home%20DigitalX&euidlls=cJwTatF42Nt5yg.FoLmeMqQO3_u58GOlqEwLjpzQU3Sgu.pAb52dVg--&sd=24&url=https%3A%2F%2Fwww.aireuropa.com%2Fot%2Fen%2Fhome&urlp=%2FMarket_OT%2FLang_EN%2FCat_Home%2FName_Home%20DigitalX%2FID_HOMD&idioma=EN&profile=VISITOR&ss=2560x1440&mercado=OT&evariant=2-2&pggrp=Home_desktop&",
            "tagName": "SCRIPT"
        },
        {
            "src": "https://zn2527vpprm9asdmc-aireuropa.siteintercept.qualtrics.com/SIE/?Q_ZID=ZN_2527VpPRm9AsDmC",
            "tagName": "SCRIPT"
        },
        {
            "src": "",
            "tagName": "SCRIPT"
        }
    ]


c_vm.memory.HTMLCollection.tempBodyChildren = {};
for (let index = 0; index < c_vm.memory.tempBodyScriptChildren.length; index++) {
    c_vm.memory.HTMLCollection.tempBodyChildren[index] = c_vm.memory.tempBodyScriptChildren[index];
}
c_vm.memory.HTMLCollection.tempBodyChildren.__proto__ = HTMLCollection.prototype;


document = {};
document.location = location;
document.body = c_vm.memory.htmlelements["body"]();
document.body.children = c_vm.memory.HTMLCollection.tempBodyChildren;
document.head = c_vm.memory.htmlelements["htmlHeadElement"]();
document.head.children = c_vm.memory.HTMLCollection.tempHeadChildren;
document.documentElement = c_vm.memory.htmlelements["htmlHtmlElement"]();
document.documentElement.children = c_vm.memory.HTMLCollection.temphtmChildren;
document.createElement = function createElement(tagName) {
    // debugger;
    var tagname = tagName.toLowerCase() + "";
    var ele;
    if (c_vm.memory.htmlelements[tagname] == undefined) {
        ele = c_vm.proxy(new class createElement {
        });
    } else {
        ele = c_vm.memory.htmlelements[tagname]();
    }
    // c_vm.memory.RunElementList.push(ele);
    return ele;


};
c_vm.safefunction(document.createElement);


document.addEventListener = function addEventListener(type, callback) {

    if (type === "online") {
        return; // 啥也不做
    }
    // console.log(type)
    // if (typeof(c_vm.memory.listeners) === "undefined"){
    //     c_vm.memory.listeners = {};
    // };
    // if(!(type in c_vm.memory.listeners)) {
    //     c_vm.memory.listeners[type] = [];
    // }
    // c_vm.memory.listeners[type].push(callback);
};
c_vm.safefunction(document.addEventListener);


document.getElementsByTagName = function getElementsByTagName(name_) {
    // debugger;
    switch (name_) {
        case "script":
            return c_vm.memory.HTMLCollection.scriptcollections;
        default:
            return c_vm.proxy({});
    }

};
c_vm.safefunction(document.getElementsByTagName);


document.createAttribute = function createAttribute(name) {
};
c_vm.safefunction(document.createAttribute);
document.createElementNS = function createElementNS(name) {
};
c_vm.safefunction(document.createElementNS);


c_vm.memory.document_ = function () {
    var document_ = new (function () {
    });
    document_.createElement = document.createElement;
    document_.createAttribute = document.createAttribute;
    document_.createElementNS = document.createElementNS;

    document_.__proto__ = HTMLDocument.prototype;
    HTMLDocument.prototype.__proto__ = Document.prototype;
    Document.prototype.__proto__ = EventTarget.prototype;
    return document_;
};


/////////////////////////////////////////////////
c_vm.memory.userAgentData = {};

NavigatorUAData = function NavigatorUAData() {
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(NavigatorUAData);

Object.defineProperties(NavigatorUAData.prototype, {
    [Symbol.toStringTag]: {
        value: "NavigatorUAData",
        configurable: true
    }
});


NavigatorUAData.prototype.brands = [
    {"brand": "Not)A;Brand", "version": "8"},
    {"brand": "Chromium", "version": "141"},
    {"brand": "Google Chrome", "version": "141"}
];
NavigatorUAData.prototype.mobile = false;
NavigatorUAData.prototype.platform = "macOS";


for (userAgentDataAttr in NavigatorUAData.prototype) {    //遍历原型属性
    c_vm.memory.userAgentData[userAgentDataAttr] = NavigatorUAData.prototype[userAgentDataAttr];
    NavigatorUAData.prototype.__defineGetter__(userAgentDataAttr, function () {
        throw new TypeError("Illegal invocation");
    });
}
;

c_vm.memory.userAgentData.__proto__ = NavigatorUAData.prototype;
/////////////////////////////////////////////////

/////////////////////// Navigator
c_vm.AddPlugin = function (data) {
    if (c_vm.memory.PluginArray.temp == undefined) {
        c_vm.memory.PluginArray.temp = []
    }
    c_vm.memory.PluginArray.temp.push(data);
};
c_vm.AddPlugin({
    description: "Portable Document Format",
    filename: "internal-pdf-viewer",
    name: "PDF Viewer",
    MimeTypes: [{
        description: "Portable Document Format",
        suffixes: "pdf",
        type: "application/pdf"
    }, {description: "Portable Document Format", suffixes: "pdf", type: "text/pdf"}]
});
c_vm.AddPlugin({
    description: "Portable Document Format",
    filename: "internal-pdf-viewer",
    name: "Chrome PDF Viewer",
    MimeTypes: [{
        description: "Portable Document Format",
        suffixes: "pdf",
        type: "application/pdf"
    }, {description: "Portable Document Format", suffixes: "pdf", type: "text/pdf"}]
});
c_vm.AddPlugin({
    description: "Portable Document Format",
    filename: "internal-pdf-viewer",
    name: "Chromium PDF Viewer",
    MimeTypes: [{
        description: "Portable Document Format",
        suffixes: "pdf",
        type: "application/pdf"
    }, {description: "Portable Document Format", suffixes: "pdf", type: "text/pdf"}]
});
c_vm.AddPlugin({
    description: "Portable Document Format",
    filename: "internal-pdf-viewer",
    name: "Microsoft Edge PDF Viewer",
    MimeTypes: [{
        description: "Portable Document Format",
        suffixes: "pdf",
        type: "application/pdf"
    }, {description: "Portable Document Format", suffixes: "pdf", type: "text/pdf"}]
});
c_vm.AddPlugin({
    description: "Portable Document Format",
    filename: "internal-pdf-viewer",
    name: "WebKit built-in PDF",
    MimeTypes: [{
        description: "Portable Document Format",
        suffixes: "pdf",
        type: "application/pdf"
    }, {description: "Portable Document Format", suffixes: "pdf", type: "text/pdf"}]
});


c_vm.memory.navigator = {}
Navigator = function Navigator() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(Navigator);
Object.defineProperties(Navigator.prototype, {
    [Symbol.toStringTag]: {
        value: "Navigator",
        configurable: true
    }
});
Navigator.prototype.vendorSub = '';
Navigator.prototype.productSub = '20030107';
Navigator.prototype.vendor = "Google Inc.";
Navigator.prototype.maxTouchPoints = 256;
Navigator.prototype.scheduling = {};
Navigator.prototype.userActivation = {hasBeenActive: true, isActive: true};
Navigator.prototype.doNotTrack = null;
Navigator.prototype.geolocation = {hasBeenActive: true, isActive: true};
// Navigator.prototype.connection = {rtt: 50};
Navigator.prototype.connection = {rtt: 50};                 /////////////////需要改
Navigator.prototype.plugins = null;
Navigator.prototype.mimeTypes = {};
Navigator.prototype.pdfViewerEnabled = true;
Navigator.prototype.webkitTemporaryStorage = {};
Navigator.prototype.webkitPersistentStorage = {};
Navigator.prototype.windowControlsOverlay = {visible: false, ongeometrychange: null};
Navigator.prototype.hardwareConcurrency = 12;
Navigator.prototype.cookieEnabled = true;
Navigator.prototype.appCodeName = "Mozilla";
Navigator.prototype.appName = "Netscape";
Navigator.prototype.appVersion = '5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
Navigator.prototype.platform = "MacIntel";
Navigator.prototype.product = 'Gecko';
Navigator.prototype.userAgent = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
Navigator.prototype.language = 'zh-CN';
Navigator.prototype.languages = ['zh-CN', 'zh-TW', 'en-US', 'en'];
Navigator.prototype.onLine = true;
Navigator.prototype.webdriver = false;
Navigator.prototype.getGamepads = function getGamepads() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.getGamepads);
Navigator.prototype.javaEnabled = function javaEnabled() {
    return true
};
c_vm.safefunction(Navigator.prototype.javaEnabled);
Navigator.prototype.sendBeacon = function sendBeacon() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.sendBeacon);
Navigator.prototype.vibrate = function vibrate() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.vibrate);
Navigator.prototype.deprecatedRunAdAuctionEnforcesKAnonymity = false;
Navigator.prototype.protectedAudience = function protectedAudience() {
    debugger
};
c_vm.safefunction(Navigator.prototype.protectedAudience);
Navigator.prototype.bluetooth = {};
Navigator.prototype.storageBuckets = {};
Navigator.prototype.clipboard = {};
Navigator.prototype.credentials = {};
Navigator.prototype.keyboard = {};
Navigator.prototype.managed = {onmanagedconfigurationchange: null};
Navigator.prototype.mediaDevices = {ondevicechange: null};
Navigator.prototype.storage = {};
Navigator.prototype.serviceWorker = {
    controller: null,
    ready: {},
    oncontrollerchange: null,
    onmessage: null,
    onmessageerror: null
};
Navigator.prototype.virtualKeyboard = {
    boundingRect: {
        bottom: 0,
        height: 0,
        left: 0,
        right: 0,
        top: 0,
        width: 0,
        x: 0,
        y: 0
    }, overlaysContent: false, ongeometrychange: null
};
Navigator.prototype.wakeLock = {};
Navigator.prototype.deviceMemory = 8;
Navigator.prototype.userAgentData = c_vm.memory.userAgentData;
Navigator.prototype.cookieDeprecationLabel = {};
Navigator.prototype.identity = {};
Navigator.prototype.login = {};
Navigator.prototype.ink = {};
Navigator.prototype.mediaCapabilities = {};
Navigator.prototype.devicePosture = function devicePosture() {
};
c_vm.safefunction(Navigator.prototype.devicePosture);
Navigator.prototype.hid = {onconnect: null, ondisconnect: null};
Navigator.prototype.locks = {};
Navigator.prototype.gpu = {wgslLanguageFeatures: {}};
Navigator.prototype.mediaSession = {metadata: null, playbackState: 'none'};
Navigator.prototype.permissions = {};
Navigator.prototype.presentation = {defaultRequest: null, receiver: null};
Navigator.prototype.serial = {onconnect: null, ondisconnect: null};
Navigator.prototype.usb = {onconnect: null, ondisconnect: null};
Navigator.prototype.xr = {ondevicechange: null};
Navigator.prototype.adAuctionComponents = function adAuctionComponents() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.adAuctionComponents);
Navigator.prototype.runAdAuction = function runAdAuction() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.runAdAuction);
Navigator.prototype.canLoadAdAuctionFencedFrame = function canLoadAdAuctionFencedFrame() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.canLoadAdAuctionFencedFrame);
Navigator.prototype.canShare = function canShare() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.canShare);
Navigator.prototype.share = function share() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.share);
Navigator.prototype.clearAppBadge = function clearAppBadge() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.clearAppBadge);
Navigator.prototype.getBattery = function getBattery() {
};
c_vm.safefunction(Navigator.prototype.getBattery);
Navigator.prototype.getUserMedia = function getUserMedia() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.getUserMedia);
Navigator.prototype.requestMIDIAccess = function requestMIDIAccess() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.requestMIDIAccess);
Navigator.prototype.requestMediaKeySystemAccess = function requestMediaKeySystemAccess() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.requestMediaKeySystemAccess);
Navigator.prototype.setAppBadge = function setAppBadge() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.setAppBadge);
Navigator.prototype.webkitGetUserMedia = function webkitGetUserMedia() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.webkitGetUserMedia);
Navigator.prototype.clearOriginJoinedAdInterestGroups = function clearOriginJoinedAdInterestGroups() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.clearOriginJoinedAdInterestGroups);
Navigator.prototype.createAuctionNonce = function createAuctionNonce() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.createAuctionNonce);
Navigator.prototype.joinAdInterestGroup = function joinAdInterestGroup() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.joinAdInterestGroup);
Navigator.prototype.leaveAdInterestGroup = function leaveAdInterestGroup() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.leaveAdInterestGroup);
Navigator.prototype.updateAdInterestGroups = function updateAdInterestGroups() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.updateAdInterestGroups);
Navigator.prototype.deprecatedReplaceInURN = function deprecatedReplaceInURN() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.deprecatedReplaceInURN);
Navigator.prototype.deprecatedURNToURL = function deprecatedURNToURL() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.deprecatedURNToURL);
Navigator.prototype.getInstalledRelatedApps = function getInstalledRelatedApps() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.getInstalledRelatedApps);
Navigator.prototype.getInterestGroupAdAuctionData = function getInterestGroupAdAuctionData() {
};
c_vm.safefunction(Navigator.prototype.getInterestGroupAdAuctionData);
Navigator.prototype.registerProtocolHandler = function registerProtocolHandler() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.registerProtocolHandler);
Navigator.prototype.unregisterProtocolHandler = function unregisterProtocolHandler() {
    debugger;
};
c_vm.safefunction(Navigator.prototype.unregisterProtocolHandler);


navigator = {}
navigator.__proto__ = Navigator.prototype;


/////////////////////////////////////////////////////////////////////////
c_vm.memory.MimeType = {}
MimeType = function MimeType() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(MimeType);
Object.defineProperties(MimeType.prototype, {
    [Symbol.toStringTag]: {
        value: "MimeType",
        configurable: true
    }
});
MimeType.prototype.description = "";
MimeType.prototype.enabledPlugin = null;
MimeType.prototype.suffixes = "";
MimeType.prototype.type = "";
for (var pr in MimeType.prototype) {
    if (typeof (MimeType.prototype[pr]) != "function") {
        MimeType.prototype.__defineGetter__(pr, function () {
            throw new TypeError("Illegal constructor");
        });
    }
}
c_vm.memory.MimeType.new = function (data, initPlugin) {
    var mimetype = {};
    if (data != undefined) {
        mimetype.description = data.description;
        mimetype.suffixes = data.suffixes;
        mimetype.type = data.type;
        mimetype.enabledPlugin = initPlugin;
    }

    mimetype.__proto__ = MimeType.prototype;
    return mimetype;
}

c_vm.memory.Plugin = {}    //浏览器没有的东西就给它放内存里
Plugin = function Plugin() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(Plugin);
c_vm.memory.Plugin.iterator = function values() {
    debugger;
    return {
        next: function () {
            if (this.index_ == undefined) {
                this.index_ = 0;
            }
            var temp = this.self_[this.index_];
            this.index_++;
            if (temp != undefined) {
                return {done: false, falvalue: temp};
            } else {
                return {done: true, falvalue: temp};
            }
        },
        self_: this
    }
};
c_vm.safefunction(c_vm.memory.Plugin.iterator);

Object.defineProperties(Plugin.prototype, {
    [Symbol.toStringTag]: {
        value: "Plugin",
        configurable: true
    },
    [Symbol.iterator]: {
        value: c_vm.memory.Plugin.iterator,
        configurable: true
    }
});
///////////////////////////////////////
Plugin.prototype.description = "";
Plugin.prototype.filename = "";
Plugin.prototype.name = "";
Plugin.prototype.length = 0;

Plugin.prototype.item = function item(index) {

    return this[index];
};
c_vm.safefunction(Plugin.prototype.item);
Plugin.prototype.namedItem = function namedItem(key) {

    return this[key];
};
c_vm.safefunction(Plugin.prototype.namedItem);

for (var pr in Plugin.prototype) {
    if (typeof (Plugin.prototype[pr]) != "function") {
        Plugin.prototype.__defineGetter__(pr, function () {
            throw new TypeError("Illegal constructor");
        });
    }
}
c_vm.memory.Plugin.new = function (data) {
    var plugin = {};

    if (data != undefined) {
        plugin.description = data.description;
        plugin.filename = data.filename;
        plugin.name = data.name;
        //MimeType
        if (data.MimeTypes != undefined) {
            for (let mtindex = 0; mtindex < data.MimeTypes.length; mtindex++) {
                var mimeTypedata = data.MimeTypes[mtindex];
                ///////
                var mimeType = c_vm.memory.MimeType.new(mimeTypedata, plugin);

                plugin[mtindex] = mimeType;
                //plugin[mimeType.type] = mimeType;
                Object.defineProperty(plugin, mimeType.type, {
                    value: mimeType

                });
            }

            plugin.length = data.MimeTypes.length;
        }
    }

    plugin.__proto__ = Plugin.prototype;
    return plugin;
}


PluginArray = function PluginArray() {
    throw TypeError('Illegal constructor');
};
c_vm.safefunction(PluginArray);
c_vm.memory.PluginArray.iterator = function values() {
    debugger;
};
c_vm.safefunction(c_vm.memory.PluginArray.iterator);
Object.defineProperties(PluginArray.prototype, {
    [Symbol.toStringTag]: {
        value: "PluginArray",
        configurable: true
    },
    [Symbol.iterator]: {
        value: c_vm.memory.PluginArray.iterator,
        configurable: true
    }
});
PluginArray.prototype.item = function item(index) {

    return this[index];
};
c_vm.safefunction(PluginArray.prototype.item);
PluginArray.prototype.namedItem = function namedItem(key) {
    return this[key];
};
c_vm.safefunction(PluginArray.prototype.namedItem);
PluginArray.prototype.refresh = function refresh() {
    debugger;
};
c_vm.safefunction(PluginArray.prototype.refresh);
PluginArray.prototype.length = 0;
for (var pr in PluginArray.prototype) {
    if (typeof (PluginArray.prototype[pr]) != "function") {
        PluginArray.prototype.__defineGetter__(pr, function () {
            throw new TypeError("Illegal invocation");
        });
    }
}
c_vm.memory.PluginArray.plugins = {};
if (c_vm.memory.PluginArray.temp != undefined) {
    for (let index = 0; index < c_vm.memory.PluginArray.temp.length; index++) {
        var plugintemp = c_vm.memory.Plugin.new(c_vm.memory.PluginArray.temp[index]);

        c_vm.memory.PluginArray.plugins[index] = plugintemp;
        Object.defineProperty(c_vm.memory.PluginArray.plugins, plugintemp.name, {
            value: plugintemp
        })
    }
    c_vm.memory.PluginArray.plugins.length = c_vm.memory.PluginArray.temp.length;
}
c_vm.memory.PluginArray.plugins.__proto__ = PluginArray.prototype;
Navigator.prototype.plugins = c_vm.memory.PluginArray.plugins;


c_vm.memory.MimeTypeArray = {}
MimeTypeArray = function MimeTypeArray() {//构造函数
    throw new TypeError("Illegal constructor");
};
c_vm.safefunction(MimeTypeArray);
c_vm.memory.MimeTypeArray.iterator = function values() {
    debugger;

};
c_vm.safefunction(c_vm.memory.MimeTypeArray.iterator);
Object.defineProperties(MimeTypeArray.prototype, {
    [Symbol.toStringTag]: {
        value: "MimeTypeArray",
        configurable: true
    },
    [Symbol.iterator]: {
        value: c_vm.memory.MimeTypeArray.iterator,
        configurable: true
    }
});

//////////////////////////////////////////////////////

MimeTypeArray.prototype.item = function item(index) {
    debugger;
    return this[index];
};
c_vm.safefunction(MimeTypeArray.prototype.item);
MimeTypeArray.prototype.namedItem = function namedItem(key) {
    debugger;
    return this[key];
};
c_vm.safefunction(MimeTypeArray.prototype.namedItem);
MimeTypeArray.prototype.length = 0;
for (var pr in MimeTypeArray.prototype) {
    if (typeof (MimeTypeArray.prototype[pr]) != "function") {
        MimeTypeArray.prototype.__defineGetter__(pr, function () {
            throw new TypeError("Illegal constructor");
        });
    }
}
//////////////////////////////////////////////////////


//依赖注入
navigator.mimeTypes = {}
navigator.mimeTypes.temp = 0;
for (let pindex = 0; pindex < navigator.plugins.length; pindex++) {
    var plugin_ = navigator.plugins.item(pindex);
    for (let mindex = 0; mindex < plugin_.length; mindex++) {
        var mimeType_ = plugin_.item(mindex)
        if (navigator.mimeTypes[mimeType_.type] == undefined) {
            navigator.mimeTypes[navigator.mimeTypes.temp] = mimeType_;
            Object.defineProperty(navigator.mimeTypes, mimeType_.type, {
                value: mimeType_
            });
            navigator.mimeTypes.temp++;
        }
    }
}
navigator.mimeTypes.length = navigator.mimeTypes.temp;
delete navigator.mimeTypes.temp;
navigator.mimeTypes.__proto__ = MimeTypeArray.prototype;

const SHORT_FAKE_DURL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAAXNSR0IArs4c6QAAAA9JREFUGFdjZEADjKQLAAAA7gAFLaYDxAAAAABJRU5ErkJggg==";
const LONG_FAKE_DURL = 'data:image/png;base64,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';
const THIRD_FAKE_DURL = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUAAAAFCAYAAACNbyblAAAAAXNSR0IArs4c6QAAAEFJREFUGFdjZMACGEFihrLqUiD6/OObz0A0WHBWnYb7lLU/JC5dfbAQLggzQfnSFuO7ej5nwSphQFbL6Mzja+dMAPs6Ewa5XLTyAAAAAElFTkSuQmCC';
const THIRD_FOUR_DURL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAYAAACp8Z5+AAAAAXNSR0IArs4c6QAAAA9JREFUGFdjZEADjKQLAAAA7gAFLaYDxAAAAABJRU5ErkJggg==";

const fakeWebGLContext = {
    getParameter: function (param) {
        // 可按需返回特定值
        if (param === 33901) return [1, 511];
        if (param === 33902) return [1, 1];
        if (param === 3413) return 8;
        if (param === 3412) return 8;
        if (param === 3414) return 24;
        if (param === 3411) return 8;
        if (param === 34047) return 16;
        if (param === 35661) return 32;
        if (param === 34076) return 16384;
        if (param === 36349) return 1024;
        if (param === 34024) return 16384;
        if (param === 34930) return 16;
        if (param === 3379) return 16384;
        if (param === 36348) return 30;
        if (param === 34921) return 16;
        if (param === 35660) return 16;
        if (param === 34962) return 16;
        if (param === 36347) return 1024;
        if (param === 3386) return [16384, 16384];
        if (param === 3410) return 8;
        if (param === 7937) return "WebKit WebGL";
        if (param === 35724) return "WebGL GLSL ES 3.00 (OpenGL ES GLSL ES 3.0 Chromium)";
        if (param === 3415) return 0;
        if (param === 7936) return "WebKit";
        if (param === 7938) return "WebGL 2.0 (OpenGL ES 3.0 Chromium)";
        if (param === 37445) return "Google Inc. (Apple)";
        if (param === 37446) return "ANGLE (Apple, ANGLE Metal Renderer: Apple M2 Pro, Unspecified Version)";
        return null;
    },
    getExtension: function (name) {
        if (name === 'EXT_texture_filter_anisotropic') {
            return {
                MAX_TEXTURE_MAX_ANISOTROPY_EXT: 34047,
                TEXTURE_MAX_ANISOTROPY_EXT: 34046,
            }
        } // 模拟支持某些扩展
        if (name === 'WEBGL_debug_renderer_info') {
            return {
                UNMASKED_RENDERER_WEBGL: 37446,
                UNMASKED_VENDOR_WEBGL: 37445,
            }
        }
        return null
    },
    getContextAttributes: function () {
        return {
            "alpha": true,
            "antialias": true,
            "depth": true,
            "desynchronized": false,
            "failIfMajorPerformanceCaveat": false,
            "powerPreference": "default",
            "premultipliedAlpha": true,
            "preserveDrawingBuffer": false,
            "stencil": false,
            "xrCompatible": false
        }
    },
    ARRAY_BUFFER: 34962,
    UNMASKED_RENDERER_WEBGL: 37446,
    UNMASKED_VENDOR_WEBGL: 37445,
    VENDOR: 7936,
    VERSION: 7938,
    STENCIL_BITS: 3415,
    SHADING_LANGUAGE_VERSION: 35724,
    RENDERER: 7937,
    RED_BITS: 3410,
    MAX_VIEWPORT_DIMS: 3386,
    MAX_VERTEX_UNIFORM_VECTORS: 36347,
    MAX_VERTEX_TEXTURE_IMAGE_UNITS: 34962,
    MAX_VERTEX_ATTRIBS: 34921,
    MAX_VARYING_VECTORS: 36348,
    MAX_TEXTURE_SIZE: 3379,
    MAX_TEXTURE_IMAGE_UNITS: 34930,
    MAX_RENDERBUFFER_SIZE: 34024,
    MAX_FRAGMENT_UNIFORM_VECTORS: 36349,
    MAX_CUBE_MAP_TEXTURE_SIZE: 34076,
    MAX_COMBINED_TEXTURE_IMAGE_UNITS: 35661,
    DEPTH_BITS: 3414,
    GREEN_BITS: 3411,
    BLUE_BITS: 3412,
    ALPHA_BITS: 3413,
    VERTEX_SHADER: 35633,
    TRIANGLE_STRIP: 5,
    ALIASED_LINE_WIDTH_RANGE: 33902,
    ALIASED_POINT_SIZE_RANGE: 33901,
    FLOAT: 5126,
    HIGH_FLOAT: 36338,
    MEDIUM_FLOAT: 36337,
    LOW_FLOAT: 36336,
    FRAGMENT_SHADER: 35632,
    HIGH_INT: 35632,
    MEDIUM_INT: 36340,
    LOW_INT: 36339,
    canvas: {
        toDataURL: function () {
            return "data:image/png;base64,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";
        }
    },
    bindBuffer: function (target, buffer) {
    },
    getShaderPrecisionFormat: function (target, buffer) {
        if (target === 35633 && buffer === 36338) {
            return {precision: 23, rangeMax: 127, rangeMin: 127};
        }
        if (target === 35633 && buffer === 36337) {
            return {precision: 23, rangeMax: 127, rangeMin: 127};
        }
        if (target === 35633 && buffer === 36336) {
            return {precision: 23, rangeMax: 127, rangeMin: 127};
        }
        if (target === 35632 && buffer === 36338) {
            return {precision: 23, rangeMax: 127, rangeMin: 127};
        }
        if (target === 35632 && buffer === 36337) {
            return {precision: 23, rangeMax: 127, rangeMin: 127};
        }
        if (target === 35632 && buffer === 36336) {
            return {precision: 23, rangeMax: 127, rangeMin: 127};
        }
        return {rangeMin: 31, rangeMax: 30, precision: 0}

    },
    readPixels: function (target, buffer) {
    },
    compileShader: function (target, buffer) {
    },
    attachShader: function (target, buffer) {
    },
    linkProgram: function (target, buffer) {
    },
    useProgram: function (target, buffer) {
    },
    vertexPosAttrib: function (target, buffer) {
    },
    createShader: function (target, buffer) {
    },
    bufferData: function (target, buffer) {
    },
    shaderSource: function (target, buffer) {
    },
    getUniformLocation: function (target, buffer) {
    },
    getAttribLocation: function (target, buffer) {
    },
    enableVertexAttribArray: function (target, buffer) {
    },
    vertexAttribPointer: function (target, buffer) {
    },
    uniform2f: function (target, buffer) {
    },
    getSupportedExtensions: function (target, buffer) {
        return ['EXT_clip_control', 'EXT_color_buffer_float', 'EXT_color_buffer_half_float', 'EXT_conservative_depth', 'EXT_depth_clamp', 'EXT_disjoint_timer_query_webgl2', 'EXT_float_blend', 'EXT_polygon_offset_clamp', 'EXT_render_snorm', 'EXT_texture_compression_bptc', 'EXT_texture_compression_rgtc', 'EXT_texture_filter_anisotropic', 'EXT_texture_mirror_clamp_to_edge', 'EXT_texture_norm16', 'KHR_parallel_shader_compile', 'NV_shader_noperspective_interpolation', 'OES_draw_buffers_indexed', 'OES_sample_variables', 'OES_shader_multisample_interpolation', 'OES_texture_float_linear', 'WEBGL_blend_func_extended', 'WEBGL_clip_cull_distance', 'WEBGL_compressed_texture_astc', 'WEBGL_compressed_texture_etc', 'WEBGL_compressed_texture_etc1', 'WEBGL_compressed_texture_pvrtc', 'WEBGL_compressed_texture_s3tc', 'WEBGL_compressed_texture_s3tc_srgb', 'WEBGL_debug_renderer_info', 'WEBGL_debug_shaders', 'WEBGL_lose_context', 'WEBGL_multi_draw', 'WEBGL_polygon_mode', 'WEBGL_provoking_vertex', 'WEBGL_render_shared_exponent', 'WEBGL_stencil_texturing']
    },
    drawArrays: function (target, buffer) {
    },
    createProgram: function (target, buffer) {
        return {
            vertexPosAttrib: 0,
            offsetUniform: 0,
        }
    },
    createBuffer: function () {
        // 你可以根据需要返回真实对象或伪造对象
        // 尽量模拟浏览器返回的结构
        const buffer = {
            itemSize: 0,
            numItems: 0,
            __fakeBuffer: true,
            _uuid: Math.random().toString(36).substring(2),
        };
        return buffer;
    },
    // 可添加更多伪 API
};


(function () {
    // 1. 定义要“检测出”的字体集合
    const DETECTED_FONTS = new Set([
        "ArialUnicodeMS",
        "GillSans",
        "HelveticaNeue"
    ]);

    // 2. 定义“基线”度量值（其它字体返回它，视作“未安装”）
    const BASE_METRIC = {
        width: 100,
        actualBoundingBoxAscent: 50,
        actualBoundingBoxDescent: 20,
        actualBoundingBoxLeft: 0,
        actualBoundingBoxRight: 100
    };

    // 3. 定义“差异”度量值（被检测出的字体返回它，视作“已安装”）
    const DIFF_METRIC = {
        width: 110,
        actualBoundingBoxAscent: 55,
        actualBoundingBoxDescent: 22,
        actualBoundingBoxLeft: -5,
        actualBoundingBoxRight: 105
    };

    // 4. 原生接口备份
    let canvasToDataURLCallCount = 0;
    const origGetContext = window.HTMLCanvasElement.prototype.getContext;
    const origToDataURL = window.HTMLCanvasElement.prototype.toDataURL;

    // 5. Hook toDataURL：模拟 image/webp 支持 + 不同调用次数返回不同 base64
    window.HTMLCanvasElement.prototype.toDataURL = function (...args) {
        if (args[0] === "image/webp") {
            return "data:image/webp;base64,FAKE_WEBP_BASE64_DATA==";
        }

        canvasToDataURLCallCount++;
        switch (canvasToDataURLCallCount) {
            case 1:
                return SHORT_FAKE_DURL;
            case 2:
                return LONG_FAKE_DURL;
            case 3:
                return THIRD_FAKE_DURL;
            case 4:
                return THIRD_FOUR_DURL;
            default:
                return "data:image/png;base64,default_fake_base64";
        }
    };

    // 6. Hook getContext：为 2d 上打补丁，模拟 measureText
    window.HTMLCanvasElement.prototype.getContext = function (type) {
        // —— 2d canvas ——
        if (type === "2d") {
            const canvas = this;
            const ctx = origGetContext.call(canvas, type);
            if (!ctx) return ctx;

            // 6.1 标记是否 draw 过
            ctx.__hasDraw = false;
            const wrapDrawFn = fnName => {
                const orig = ctx[fnName];
                if (typeof orig === "function") {
                    ctx[fnName] = function (...args) {
                        this.__hasDraw = true;
                        return orig.apply(this, args);
                    };
                }
            };
            ["fillText", "arc", "rect", "fillRect", "strokeRect", "drawImage"]
                .forEach(wrapDrawFn);

            // 6.2 重写 measureText，根据 ctx.font 的主字体名字，返回 BASE_METRIC 或 DIFF_METRIC
            const origMeasure = ctx.measureText;
            ctx.measureText = function (text) {
                // 切出 “72px FONTNAME, fallback…” 中的 FONTNAME
                const fontStr = this.font || "";
                const fams = fontStr
                    .split(" ")
                    .slice(1)               // 丢掉 “72px”
                    .join(" ")
                    .split(",")             // 逗号分隔
                    .map(s => s.trim());
                const primary = fams[0] || "";

                // 选 BASE 或 DIFF
                const metric = DETECTED_FONTS.has(primary)
                    ? DIFF_METRIC
                    : BASE_METRIC;

                // 返回一个新对象，避免被后续篡改
                return {...metric};
            };

            return ctx;
        }

        // —— WebGL ——
        if (
            type === "webgl" ||
            type === "webgl2" ||
            type === "experimental-webgl"
        ) {
            return fakeWebGLContext;
        }

        // —— 其它类型 fallback ——
        return origGetContext.call(this, type);
    };
})();
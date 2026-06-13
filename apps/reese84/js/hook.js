// ==UserScript==
// @name         Hook Malaysia Airlines Dynamic JS
// @namespace    https://online.malaysiaairlines.com/
// @version      2.0
// @description  拦截动态参数JS文件并Hook reese84interrogator
// @author       You
// @match        https://online.malaysiaairlines.com/*
// @grant        unsafeWindow
// @grant        GM_xmlhttpRequest
// @grant        GM_addStyle
// @run-at       document-start
// ==/UserScript==

(function() {
    'use strict';

    console.log('🚀 Hook脚本启动，当前URL:', window.location.href);

    // 目标JS文件基础URL
    const targetJsBase = '/eyward-both-in-good-milld-Ile-his-shough-them-th/1C6gqW7DCJxcjna2gXOHEpZ86Z_N1PlOqK21enI-F7g';

    // 监听所有网络请求
    interceptNetworkRequests();

    // 同时设置全局Hook作为备份
    setupGlobalHook();

    function interceptNetworkRequests() {
        console.log('📡 开始拦截网络请求...');

        // 1. Hook fetch API
        if (window.fetch) {
            const originalFetch = window.fetch;
            window.fetch = function(url, options) {
                const requestUrl = typeof url === 'string' ? url : url.url || url.toString();

                if (isTargetJsUrl(requestUrl)) {
                    console.log('🎯 拦截fetch请求:', requestUrl);

                    return originalFetch.call(this, url, options)
                        .then(response => {
                            if (response.ok) {
                                return response.clone().text()
                                    .then(jsContent => {
                                        console.log('📄 获取JS内容成功，长度:', jsContent.length);
                                        const hookedJs = injectHookIntoJs(jsContent, requestUrl);
                                        return new Response(new Blob([hookedJs], {
                                            type: 'application/javascript'
                                        }), response);
                                    });
                            }
                            return response;
                        })
                        .catch(err => {
                            console.error('❌ fetch拦截错误:', err);
                            return originalFetch.call(this, url, options);
                        });
                }
                return originalFetch.call(this, url, options);
            };
            console.log('✅ fetch API已Hook');
        }

        // 2. Hook XMLHttpRequest
        const originalXHROpen = XMLHttpRequest.prototype.open;
        const originalXHRSend = XMLHttpRequest.prototype.send;

        XMLHttpRequest.prototype.open = function(method, url) {
            this._requestUrl = url;
            if (isTargetJsUrl(url)) {
                console.log('🎯 拦截XHR请求:', url);

                const originalOnReadyStateChange = this.onreadystatechange;
                const originalOnLoad = this.onload;

                this.onreadystatechange = function() {
                    if (this.readyState === 4 && this.status === 200) {
                        try {
                            console.log('📄 XHR获取JS成功');
                            const jsContent = this.responseText;
                            const hookedJs = injectHookIntoJs(jsContent, url);

                            // 替换responseText
                            Object.defineProperty(this, 'responseText', {
                                value: hookedJs,
                                writable: false
                            });
                        } catch (err) {
                            console.error('❌ XHR处理错误:', err);
                        }
                    }
                    if (originalOnReadyStateChange) {
                        originalOnReadyStateChange.apply(this, arguments);
                    }
                };

                this.onload = function() {
                    if (this.status === 200) {
                        try {
                            const jsContent = this.responseText;
                            const hookedJs = injectHookIntoJs(jsContent, url);

                            Object.defineProperty(this, 'responseText', {
                                value: hookedJs,
                                writable: false
                            });
                        } catch (err) {
                            console.error('❌ onload处理错误:', err);
                        }
                    }
                    if (originalOnLoad) {
                        originalOnLoad.apply(this, arguments);
                    }
                };
            }
            return originalXHROpen.apply(this, arguments);
        };

        console.log('✅ XMLHttpRequest已Hook');
    }

    function setupGlobalHook() {
        console.log('🔧 设置全局Hook...');

        // 创建script标签立即注入全局监控
        const script = document.createElement('script');
        script.textContent = `
// ========== 全局Hook ==========
(function() {
    console.log('🌍 全局Hook执行中...');

    // 方法1: 监听对象定义
    const originalDefineProperty = Object.defineProperty;
    Object.defineProperty(window, 'reese84interrogatorconstructor', {
        configurable: true,
        enumerable: true,
        get() {
            console.log('🔍 访问reese84interrogatorconstructor');
            return this._reese84interrogatorconstructor;
        },
        set(value) {
            console.log('🎯 设置reese84interrogatorconstructor:', typeof value);

            if (typeof value === 'function') {
                // 包装构造函数
                const WrappedConstructor = function(...args) {
                    console.log('🚀 reese84interrogatorconstructor实例化:', args);

                    const instance = new value(...args);

                    // Hook interrogate方法
                    if (instance.interrogate && typeof instance.interrogate === 'function') {
                        const originalInterrogate = instance.interrogate;

                        instance.interrogate = function(data, resolve) {
                            console.group('🎯 interrogate调用');
                            console.log('时间:', new Date().toISOString());
                            console.log('参数:', JSON.stringify(data, null, 2));
                            console.log('调用栈:', new Error().stack);

                            // 创建hook的resolve
                            const hookedResolve = function(result) {
                                console.log('✅ 调用完成:', result);
                                console.groupEnd();

                                if (typeof resolve === 'function') {
                                    return resolve(result);
                                }
                                return result;
                            };

                            // 调用原始方法
                            try {
                                return originalInterrogate.call(this, data, hookedResolve);
                            } catch (error) {
                                console.error('❌ 调用出错:', error);
                                console.groupEnd();
                                throw error;
                            }
                        };
                    }

                    return instance;
                };

                // 复制原型链
                WrappedConstructor.prototype = value.prototype;
                WrappedConstructor.prototype.constructor = WrappedConstructor;

                this._reese84interrogatorconstructor = WrappedConstructor;
            } else {
                this._reese84interrogatorconstructor = value;
            }
        }
    });


    function hookExistingConstructor() {
        const Original = window.reese84interrogatorconstructor;

        if (typeof Original !== 'function') return;

        window.reese84interrogatorconstructor = function(...args) {
            console.log('🔧 钩子构造函数调用');
            const instance = new Original(...args);

            if (instance.interrogate) {
                const originalInterrogate = instance.interrogate;
                instance.interrogate = function(data, resolve) {
                    console.log('📞 interrogate被调用:', data);
                    return originalInterrogate.call(this, data, resolve);
                };
            }

            return instance;
        };

        window.reese84interrogatorconstructor.prototype = Original.prototype;
        window._reese84_hooked = true;
        console.log('✅ 现有构造函数已Hook');
    }

    console.log('✅ 全局Hook设置完成');
})();
// ========== Hook结束 ==========
        `;

        document.documentElement.appendChild(script);
        script.parentNode.removeChild(script);
    }

    function isTargetJsUrl(url) {
        if (!url || typeof url !== 'string') return false;

        // 检查是否匹配目标JS文件
        const fullUrl = url.startsWith('http') ? url : new URL(url, window.location.origin).href;
        const urlObj = new URL(fullUrl);

        // 匹配路径和查询参数格式
        return urlObj.pathname.includes('1C6gqW7DCJxcjna2gXOHEpZ86Z_N1PlOqK21enI-F7g') &&
               urlObj.searchParams.has('s');
    }

    function injectHookIntoJs(originalJs, url) {
        console.log('✏️ 注入Hook到JS文件，URL:', url);

        // 简单但有效的Hook注入 - 在JS开头插入我们的Hook代码
        const hookCode = `
// ======== Tampermonkey Hook 注入 ========
console.log('🎯 Tampermonkey: JS文件已拦截，URL: ${url}');

// 主要Hook逻辑
(function() {
    'use strict';

    // 保存原始引用
    const originalWindow = window;
    let isHooked = false;
    
    // 日志存储
    window._tm_interrogate_logs = window._tm_interrogate_logs || [];

    function installHook() {
        if (isHooked) return;

        // 方式A: 监听对象定义
        const originalDefineProperty = Object.defineProperty;
        Object.defineProperty = function(obj, prop, descriptor) {
            if (obj === originalWindow && prop === 'reese84interrogatorconstructor') {
                console.log('🎯 Tampermonkey: 检测到reese84interrogatorconstructor定义');

                if (descriptor.value && typeof descriptor.value === 'function') {
                    const originalConstructor = descriptor.value;

                    descriptor.value = function(...args) {
                        console.log('🚀 Tampermonkey: 创建reese84interrogator实例');
                        const instance = new originalConstructor(...args);

                        // Hook interrogate方法
                        if (instance.interrogate) {
                            const originalInterrogate = instance.interrogate;

                            instance.interrogate = function(data, resolve) {
                                console.group('🎯 Tampermonkey: interrogate调用');
                                console.log('📊 数据:', JSON.stringify(data, null, 2));
                                console.log('🔗 URL参数:', window.location.search);

                                // 记录到全局变量并更新计数
                                window._tm_interrogate_calls = window._tm_interrogate_calls || [];
                                window._tm_interrogate_calls.push({
                                    timestamp: Date.now(),
                                    data: data,
                                    url: window.location.href
                                });
                                
                                // 更新调用计数显示
                                const callCount = window._tm_interrogate_calls.length;
                                const callCountElement = document.getElementById('tm-call-count');
                                if (callCountElement) {
                                    callCountElement.textContent = callCount;
                                }
                                
                                // 更新最后调用显示
                                const lastCallElement = document.getElementById('tm-last-call');
                                if (lastCallElement) {
                                    const timeStr = new Date().toLocaleTimeString();
                                    lastCallElement.innerHTML = \`<span style="color: #0f0;">\${timeStr}</span>\`;
                                }
                                
                                // 记录到持久化日志
                                logInterrogateCall({
                                    timestamp: Date.now(),
                                    data: data,
                                    url: window.location.href
                                });

                                // Hook resolve
                                const hookedResolve = function(result) {
                                    console.log('✅ Tampermonkey: 完成, 结果:', result);
                                    console.groupEnd();

                                    if (typeof resolve === 'function') {
                                        return resolve(result);
                                    }
                                    return result;
                                };

                                return originalInterrogate.call(this, data, hookedResolve);
                            };
                        }

                        return instance;
                    };

                    // 保持原型链
                    descriptor.value.prototype = originalConstructor.prototype;
                }
            }
            return originalDefineProperty.call(this, obj, prop, descriptor);
        };

        // 方式B: 直接全局替换
        Object.defineProperty(originalWindow, '_original_reese84', {
            configurable: true,
            get() {
                return this.__original_reese84;
            },
            set(value) {
                this.__original_reese84 = value;
            }
        });

        isHooked = true;
        console.log('✅ Tampermonkey: Hook安装完成');
    }
    
    // 记录调用日志的函数
    function logInterrogateCall(logData) {
        window._tm_interrogate_logs.push(logData);
        
        // 限制日志数量，保留最新的100条
        if (window._tm_interrogate_logs.length > 100) {
            window._tm_interrogate_logs = window._tm_interrogate_logs.slice(-100);
        }
        
        // 更新调试面板中的历史记录
        updateHistoryDisplay();
    }
    
    // 更新历史记录显示
    function updateHistoryDisplay() {
        const historyPanel = document.getElementById('tm-history-panel');
        if (historyPanel && window._tm_interrogate_logs.length > 0) {
            // 显示最近的10条记录
            const recentLogs = window._tm_interrogate_logs.slice(-10);
            let historyHTML = '<div style="font-weight: bold; margin-bottom: 5px; color: #ff0;">最近调用记录:</div>';
            
            recentLogs.forEach((log, index) => {
                const timeStr = new Date(log.timestamp).toLocaleTimeString();
                const dataPreview = typeof log.data === 'object' ? JSON.stringify(log.data) : String(log.data);
                const truncatedData = dataPreview.length > 100 ? dataPreview.substring(0, 100) + '...' : dataPreview;
                
                historyHTML += \`
                    <div style="font-size: 10px; margin: 2px 0; border-bottom: 1px solid #333; padding: 2px 0;">
                        <span style="color: #0f0;">\${timeStr}</span> - 
                        <span style="color: #aaa;">\${truncatedData}</span>
                    </div>
                \`;
            });
            
            historyPanel.innerHTML = historyHTML;
        }
    }

    // 立即尝试安装
    installHook();

    // 如果已经存在，直接Hook
    if (originalWindow.reese84interrogatorconstructor) {
        console.log('🔄 Tampermonkey: 发现已存在的构造函数');
        hookExistingConstructor(originalWindow.reese84interrogatorconstructor);
    }

    function hookExistingConstructor(Constructor) {
        if (typeof Constructor !== 'function') return;

        originalWindow.reese84interrogatorconstructor = function(...args) {
            console.log('🔧 Tampermonkey: 调用已Hook的构造函数');
            const instance = new Constructor(...args);

            if (instance.interrogate) {
                const originalInterrogate = instance.interrogate;
                instance.interrogate = function(data, resolve) {
                    console.log('📞 Tampermonkey: interrogate被调用');

                    // 简单日志
                    const logEntry = {
                        time: new Date().toISOString(),
                        data: data,
                        page: window.location.href
                    };
                    console.log('📋 调用记录:', logEntry);

                    return originalInterrogate.call(this, data, resolve);
                };
            }

            return instance;
        };

        originalWindow.reese84interrogatorconstructor.prototype = Constructor.prototype;
    }

    // 每500ms检查一次
    setInterval(() => {
        if (originalWindow.reese84interrogatorconstructor &&
            !originalWindow._tm_constructor_hooked) {
            console.log('⏱️ Tampermonkey: 定时检查发现构造函数');
            hookExistingConstructor(originalWindow.reese84interrogatorconstructor);
            originalWindow._tm_constructor_hooked = true;
        }
    }, 500);
})();
// ======== Hook注入结束 ========

`;

        return hookCode + '\n' + originalJs;
    }

    // 添加调试面板
    setTimeout(() => {
        addDebugPanel();
    }, 1000);

    function addDebugPanel() {
        const panel = document.createElement('div');
        panel.id = 'tm-debug-panel';
        panel.style.cssText = `
            position: fixed;
            top: 10px;
            right: 10px;
            background: rgba(0,0,0,0.9);
            color: #0f0;
            padding: 10px;
            border-radius: 5px;
            z-index: 999999;
            font-family: monospace;
            font-size: 12px;
            border: 2px solid #0f0;
            max-width: 500px;
            max-height: 400px;
            overflow: auto;
        `;

        panel.innerHTML = `
            <div style="color: #ff0; font-weight: bold; border-bottom: 1px solid #0f0; margin-bottom: 5px;">
                🎯 reese84interrogator Hook 监控
            </div>
            <div>状态: <span id="tm-status" style="color: #0ff;">监控中...</span></div>
            <div>页面: ${window.location.href}</div>
            <div>JS拦截: <span id="tm-js-intercept">等待中...</span></div>
            <div>Hook调用: <span id="tm-call-count">0</span> 次</div>
            <div>最后调用: <span id="tm-last-call">无</span></div>
            <div id="tm-history-panel" style="margin-top: 10px; max-height: 200px; overflow-y: auto;"></div>
            <button onclick="document.getElementById('tm-debug-panel').style.display='none'"
                    style="margin-top: 10px; padding: 2px 8px; background: #333; color: #fff; border: 1px solid #0f0;">
                隐藏
            </button>
        `;

        document.body.appendChild(panel);

        // 更新状态
        setInterval(() => {
            if (window.reese84interrogatorconstructor) {
                document.getElementById('tm-js-intercept').innerHTML =
                    `<span style="color: #0f0;">✅ 已检测到</span>`;
                document.getElementById('tm-status').innerHTML =
                    `<span style="color: #0f0;">已Hook</span>`;
            }
        }, 1000);
    }

    console.log('✅ 所有Hook设置完成');
})();
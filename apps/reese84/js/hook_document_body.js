// ==UserScript==
// @name         Direct Children Hook
// @namespace    http://tampermonkey.net/
// @version      1.0
// @description  直接Hook children属性
// @author       You
// @match        *://*/*
// @run-at       document-end
// @grant        none
// ==/UserScript==

(function() {
    'use strict';

    console.log('🎯 开始Hook document.body.children...');

    // 辅助函数：获取调用栈信息
    function getCallerInfo() {
        try {
            const stack = new Error().stack;
            if (!stack) return '无法获取调用栈';

            const lines = stack.split('\n');
            // 跳过前3行（Error对象本身、getCallerInfo、hook函数）
            const relevantLines = lines.slice(3, 8).filter(line => line.trim());
            return relevantLines.map(line => {
                // 清理行内容
                return line.replace(/at\s+/g, '→ ')
                          .replace(/\s+\(.+\)/g, '') // 移除位置信息
                          .trim();
            }).join(' ← ');
        } catch (e) {
            return '调用栈获取失败';
        }
    }

    // 主Hook函数
    function hookBodyChildren() {
        const body = document.body;
        if (!body) {
            console.log('⏳ 等待body加载...');
            setTimeout(hookBodyChildren, 100);
            return;
        }

        console.log('✅ body已加载，开始Hook...');
        console.log('body原型:', Object.getPrototypeOf(body).constructor.name);

        // 方法1：直接从Element原型获取children属性
        const elementProto = Element.prototype;
        const originalChildrenGetter = Object.getOwnPropertyDescriptor(elementProto, 'children');

        if (originalChildrenGetter && originalChildrenGetter.get) {
            console.log('✅ 找到原始children getter');

            // 直接在body实例上定义children属性
            Object.defineProperty(body, 'children', {
                get: function() {
                    console.log('='.repeat(60));
                    console.log('🚨🚨🚨 document.body.children 被访问！ 🚨🚨🚨');
                    console.log('📌 调用来源:', getCallerInfo());
                    console.log('⏰ 时间戳:', new Date().toLocaleTimeString());

                    try {
                        // 执行原始getter
                        const result = originalChildrenGetter.get.call(this);

                        console.log('📊 children信息:');
                        console.log('  数量:', result.length);
                        console.log('  元素列表:');

                        Array.from(result).forEach((child, index) => {
                            console.log(`  [${index}] ${child.tagName}`, {
                                id: child.id || '(无id)',
                                className: child.className || '(无class)',
                                nodeName: child.nodeName
                            });
                        });

                        console.log('='.repeat(60));
                        return result;

                    } catch (error) {
                        console.error('❌ 执行原始getter时出错:', error);
                        return [];
                    }
                },
                configurable: true,
                enumerable: true
            });

            console.log('✅✅✅ document.body.children Hook 安装成功！');

            // 验证Hook是否生效
            console.log('🧪 验证Hook:');
            console.log('body.children 描述符:', Object.getOwnPropertyDescriptor(body, 'children'));

            // 触发一次访问来验证
            setTimeout(() => {
                console.log('🎯 触发测试访问...');
                const children = body.children; // 这会触发Hook
                console.log('测试访问完成，children数量:', children.length);
            }, 500);

        } else {
            console.error('❌ 无法找到children属性描述符');
            console.log('尝试备用方案...');
        }
    }


    // 启动Hook
    hookBodyChildren();

    // 监听body变化（针对动态加载的页面）
    const observer = new MutationObserver((mutations) => {
        mutations.forEach((mutation) => {
            if (mutation.type === 'childList' && mutation.target === document.documentElement) {
                if (document.body && !document.body.__childrenHooked) {
                    console.log('🔄 body动态加载，重新Hook...');
                    document.body.__childrenHooked = true;
                    hookBodyChildren();
                }
            }
        });
    });

    observer.observe(document.documentElement, {
        childList: true,
        subtree: false
    });
})();
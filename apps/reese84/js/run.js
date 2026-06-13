async function getToken(ori_data){
    function toHexStr(_0x44245b) {
        for (var _0x54ad08 = "", _0x59685e = 0x7; _0x59685e >= 0x0; _0x59685e--)
            _0x54ad08 += ((_0x44245b >>> (0x4 * _0x59685e)) & 0xf)["toString"](0x10);
        return _0x54ad08;
    }

    function f(_0x583eb2, _0x1817b5, _0x3b5de2, _0x5cb97a) {
        switch (_0x583eb2) {
            case 0x0:
                return (_0x1817b5 & _0x3b5de2) ^ (~_0x1817b5 & _0x5cb97a);
            case 0x1:
            case 0x3:
                return _0x1817b5 ^ _0x3b5de2 ^ _0x5cb97a;
            case 0x2:
                return (
                    (_0x1817b5 & _0x3b5de2) ^
                    (_0x1817b5 & _0x5cb97a) ^
                    (_0x3b5de2 & _0x5cb97a)
                );
        }
    }

    function ROTL(_0x15dddc, _0x2d07b3) {
        return (_0x15dddc << _0x2d07b3) | (_0x15dddc >>> (0x20 - _0x2d07b3));
    }


    function hash(_0x51471c) {
        _0x51471c = unescape(encodeURIComponent(_0x51471c));

        for (
            var _0x275442 = [1518500249, 1859775393, 2400959708, 3395469782],
                _0x17fcb5 = (_0x51471c += String.fromCharCode(128)).length / 4 + 2,
                _0x2976ec = Math.ceil(_0x17fcb5 / 16),
                _0x27dc60 = new Array(_0x2976ec),
                _0x3a5f69 = 0;
            _0x3a5f69 < _0x2976ec;
            _0x3a5f69++
        ) {
            _0x27dc60[_0x3a5f69] = new Array(16);

            for (var _0x29611e = 0; _0x29611e < 16; _0x29611e++)
                _0x27dc60[_0x3a5f69][_0x29611e] =
                    (_0x51471c.charCodeAt(64 * _0x3a5f69 + 4 * _0x29611e) << 24) |
                    (_0x51471c.charCodeAt(64 * _0x3a5f69 + 4 * _0x29611e + 1) << 16) |
                    (_0x51471c.charCodeAt(64 * _0x3a5f69 + 4 * _0x29611e + 2) << 8) |
                    _0x51471c.charCodeAt(64 * _0x3a5f69 + 4 * _0x29611e + 3);
        }

        _0x27dc60[_0x2976ec - 1][14] = (8 * (_0x51471c.length - 1)) / Math.pow(2, 32);
        _0x27dc60[_0x2976ec - 1][14] = Math.floor(_0x27dc60[_0x2976ec - 1][14]);
        _0x27dc60[_0x2976ec - 1][15] = (8 * (_0x51471c.length - 1)) & 4294967295;

        var _0x4c719a;

        var _0x40468b;

        var _0x4daf3e;

        var _0x23297a;

        var _0x4d750f;

        var _0x1b324f = 1732584193;
        var _0x3bc559 = 4023233417;
        var _0x1af7b3 = 2562383102;
        var _0x260661 = 271733878;
        var _0x2af4dd = 3285377520;

        var _0x415c86 = new Array(80);

        for (_0x3a5f69 = 0; _0x3a5f69 < _0x2976ec; _0x3a5f69++) {
            for (var _0x30e840 = 0; _0x30e840 < 16; _0x30e840++)
                _0x415c86[_0x30e840] = _0x27dc60[_0x3a5f69][_0x30e840];

            for (_0x30e840 = 16; _0x30e840 < 80; _0x30e840++)
                _0x415c86[_0x30e840] = ROTL(
                    _0x415c86[_0x30e840 - 3] ^
                    _0x415c86[_0x30e840 - 8] ^
                    _0x415c86[_0x30e840 - 14] ^
                    _0x415c86[_0x30e840 - 16],
                    1
                );

            _0x4c719a = _0x1b324f;
            _0x40468b = _0x3bc559;
            _0x4daf3e = _0x1af7b3;
            _0x23297a = _0x260661;
            _0x4d750f = _0x2af4dd;

            for (_0x30e840 = 0; _0x30e840 < 80; _0x30e840++) {
                var _0x1fc6d5 = Math.floor(_0x30e840 / 20);

                var _0x66b167 =
                    (ROTL(_0x4c719a, 5) +
                        f(_0x1fc6d5, _0x40468b, _0x4daf3e, _0x23297a) +
                        _0x4d750f +
                        _0x275442[_0x1fc6d5] +
                        _0x415c86[_0x30e840]) &
                    4294967295;

                _0x4d750f = _0x23297a;
                _0x23297a = _0x4daf3e;
                _0x4daf3e = ROTL(_0x40468b, 30);
                _0x40468b = _0x4c719a;
                _0x4c719a = _0x66b167;
            }

            _0x1b324f = (_0x1b324f + _0x4c719a) & 4294967295;
            _0x3bc559 = (_0x3bc559 + _0x40468b) & 4294967295;
            _0x1af7b3 = (_0x1af7b3 + _0x4daf3e) & 4294967295;
            _0x260661 = (_0x260661 + _0x23297a) & 4294967295;
            _0x2af4dd = (_0x2af4dd + _0x4d750f) & 4294967295;
        }

        return (
            toHexStr(_0x1b324f) +
            toHexStr(_0x3bc559) +
            toHexStr(_0x1af7b3) +
            toHexStr(_0x260661) +
            toHexStr(_0x2af4dd)
        );
    }
    const reese84_result = await new Promise((resolve, reject) =>  {
        let date = new Date().getTime();
        let data = {
            "aih": ori_data['aih'],
            "t": {
                "marks": {
                    "total": date,
                    // "interrogation": date + parseInt(Math.random() * 100000)
                },
                "measures": {
                    // "interrogation": 162
                },
                start: () => {}
                ,
                startInternal: () => {}
                ,
                stop: () => {}
                ,
                stopInternal: () => {}
                ,
                summary: () => {}
            },
            "at": 1,
            "sic": 1,
            "slc": 1,
            "s": hash,
            "slt": date,
            "pow": function(_0x2a3765){_0x2a3765({
                "b": 0,
                "h": null,
                "t": 0,
                "r": 0,
                "i": null,
                "e": null
            })},
            "pt": 1,
            "gcs": ori_data['gcs'],
            "poi": ori_data['poi'],
            "poil": 400,
            "ws": ori_data['ws'],
            'poa': ori_data['poa'],
            "utils": {
                base64ToUint8Array: function(_0x32c0bb){
                    var _0x445986 = null;
                    var _0x564db0 = window["atob"](_0x32c0bb);
                    _0x445986 = new window["Uint8Array"](_0x564db0["length"]);
                    for (var _0x5317ef = 0x0; _0x5317ef < _0x564db0["length"]; _0x5317ef++) _0x445986[_0x5317ef] = _0x564db0["charCodeAt"](_0x5317ef);
                    return _0x445986;
                },'getBufferStats': function() {
                    for (var _0x856b9 = new Uint8Array(0x4), _0x2f76b2 = new ArrayBuffer(0x4), _0x57be0d = 0x0; _0x57be0d < _0x856b9["length"]; ++_0x57be0d)
                        _0x856b9[_0x57be0d] = Math["floor"](0x100 * Math["random"]());
                    var _0x4e1e24 = Math["floor"](_0x856b9["reduce"](function(_0xa81fed, _0x44385c) {
                        return _0xa81fed + _0x44385c;
                    }, 0x0) / _0x856b9["length"])
                      , _0x8b3897 = Math["max"]["apply"](Math, Array["from"](_0x856b9))
                      , _0x1e9e46 = Math["min"]["apply"](Math, Array["from"](_0x856b9));
                    function _0x509b56(_0x134983) {
                        var _0x345520 = new Uint32Array(_0x134983)
                          , _0x338707 = new Float32Array(_0x134983);
                        return _0x345520[0x0] = 0x7f8fffff,
                        _0x338707[0x0] = _0x338707[0x0],
                        _0x345520[0x0];
                    }
                    var _0x55e818 = _0x509b56(_0x2f76b2)
                      , _0x2c8e05 = performance["now"]()
                      , _0x47f474 = (function() {
                        for (var _0x5e06b0 = 0x0, _0x1e4313 = 0x0; _0x1e4313 < 0x10000; ++_0x1e4313)
                            _0x5e06b0 = _0x509b56(_0x2f76b2);
                        return _0x5e06b0;
                    }())
                      , _0x3d506c = performance["now"]();
                    return [_0x4e1e24, _0x8b3897, _0x1e9e46, _0x55e818, _0x47f474, Math["floor"](_0x3d506c - _0x2c8e05)];
                }
            }
        };
        var reese84interrogatorObj1 = new window.reese84interrogatorconstructor();
        reese84interrogatorObj1.interrogate(data, resolve);
        EventTarget.prototype.dispatchEvent("load");
    })
    return reese84_result
    // console.log(JSON.stringify(reese84_result))
}

// process.argv[2] = {
//     "aih": "9XUCnrLcvb5xZ35iQUI9hulTgRwG2Qb6PiVP0HLVfGc=",
//     "t": {
//         "marks": {
//             "total": 1767674720071
//         },
//         "measures": {}
//     },
//     "at": 1,
//     "sic": 1,
//     "slc": 1,
//     "slt": 1767674720071,
//     "pt": 1,
//     "gcs": [
//         "onProtectionInitialized"
//     ],
//     "poi": "[[0,0.9,[3,3,2,2]],[0,0.4,[3,0,2,2]],[0,0.5,[1,4,1,1]],[0,0.4,[4,0,1,1]],[0,0.6,[4,2,2,2]]]",
//     "poil": 400,
//     "ws": "[\"AGFzbQEAAAABBgFgAX8BfwMCAQAHCAEEaGFzaAAACgkBBwAQisYAIABqCw==\",\"AGFzbQEAAAABDAJgAX8Bf2ACf38BfwMDAgABBwgBBGhhc2gAAAq/OgKVOgICfwF9QQAhAUEfIQIDQCABIABBtRJqQer0K2xBCG1BqfEvb0Gp8S9BAm5rIgBBAEEAQQJBBRABIAIgAkECEAFBAWxBAUEBEAFqQQEgAkECEAFsQQBraxABbEEFQQUQASACQQBBfUF/QQIQAWsgAkECEAFBf2xBfyACQQIQAWxra0F/QQMQAWtrEAFsayACQX5BBBABQX5BARABakEOaxABQQBBBRABbCACQQQgAkEBEAFsQQNqIAJBARABQQRsaxABQQJBBRABbGpqQQAgAkEDEAFsIAJBAEEBEAFBAGoQAWwgAiACQQEQAUF+bEEAayACQQEQAUF+bEF+IAJBARABbGprIAJBARABQX5sahABQX5sakEAIAJBAxABbCACQQBBAEEDEAFqQQBBAhABahABbEEAQX5BACACQQIQAWxqQQAgAkEBEAFsIAJBAhABQQBsamtBACACQQEQAWxqayACQQQQAUF+bEEBaiACQQQQAUF+bCACQQQQAUF+bGtrIAJBBBABQX5saxABamtqIAJBAhABQQVsIAJBAxABbCACQX9BAhABQQFqQX9BBRABahABQQJsaiACQQBBAiACQQQQAWxBAWtBAiACQQQQAWxBAkEBEAFqa2sQAUECQQMQAWwgAkECIAJBABABbEECIAJBABABbGtBAGsQAUF+bGtrIAJBfkEFEAEgAkECEAFBfmxqIAJBAhABQX5sQX5BARABa2tBW2sQAUHIZ2xBAEF+a0F/QQMQAUF+axABakF4QVYgAkECIAJBBBABQQFsakEBIAJBBBABbEEBQQQQAWtrEAFsa2pqa0ECQQUQAUECQQIQAWpBIiACQQIQAUECbGtrIAJBAhABQQJsa0EAQfEBQQNBBRABa2sQASACaiACIAJBBBABQQBsQQFqQQAgAkEBEAFsIAJBBBABQQBsamsgAkEBEAFBAGxqEAFBHmwgAiACQQEQAUECbCACQQAQAUECbGsgAkEAEAFBAmwgAkEBEAFBAmxrakF9axABIAJBAhABQQVsbGtqQQJBAhABIAJBAUEEEAEgAkEBEAFBAWxqIAJBARABQQFsQX5qaxABbCACQX1BBBABQX0gAkEBEAFsa0HOACACQQEQAUF9bGtrQX1BARABahABIAJBAhABQQBsbGsgAkEAQX8gAkEDEAFsa0F/IAJBAxABbGoQASACQQIQAUEAbGxBBUEBEAEgAkEAQQQQASACQQEQAUEAbGpBACACQQQQAWxBfWtqIAJBBBABQQBsQQAgAkEBEAFsamsQAWxramtra0EBQQAgAkECEAFsayACQQIQAUEAbEEAQQEQAWpqIAJBARABQQBsQQBBBRABa0EAIAJBABABbEEAQQUQAWtqa0EAIAJBABABbCACQQEQAUEAbGpBAEEEEAFqahABQdDYmAFsQQAgAkEEEAEgAkEEEAFBAmxsIAJrIAJBAEEDEAFBfGsQAUECIAJBBBABbGwgAkEAQQMQAUEAQQQQAWpBfGsQAUEAbGpqIAJBBBABQQJsIAJBAEF8axABbEEDQQIQAUEIayACQQQQAUF+bEEBaiACQQQQAUF+bGsQAWogAkEAQXxrEAFBf0EEEAFsIAJBAEEBIAJBAhABbCACQQIQAUEBbGtBBGtrEAEgAkEEEAFBAmxsamprIAJBBEEAQQEQAWoQAUF/QQUQAWxBfmpBAkEFEAEgAkECQQQQAUECQQEQAWpBDmsQAWxBYSACIAJBBBABQX1sQX1BAhABaiACQQQQAUF9bEF9QQQQAWtrQap/ahABbGprIAJBAEEFEAFBACACQQAQAWxrQXxBAEEFEAFra0EAIAJBABABbGoQAUF/QQQQAWxBAEF+IAJBARABQX9sayACQQEQAUF/bEF/QQUQAWtqa0EFEAFqamtrQQBBAEEAIAJBBBABbGogAkEDEAFBAGxBACACQQMQAWxrayACQQAQAUEAbEEAQQQQAWsgAkEAEAFBAGwgAkEEEAFBAGxqa2prEAFBgM/QHGxrIAJBACACQQIQAUF9bEF9IAJBARABbGpBfSACQQIQAWxBfGtrQX0gAkEBEAFsa2sQASACQQAQAUF/bGwgAkF7QX1BAhABahABQX9saiACQQQQAUF/bCACQQQQAUF/bGsgAkEDEAFBf2xBf2trIAJBAxABQX9sakEAQRpBA0EDEAFraxABIAIgAkECEAFBemxBekEEEAFqQXpBBRABQXogAkECEAFsa2pB1DJqEAEgAkEDEAFBAGxsa2pBACACQQEQAWwgAkF/IAJBABABbEF/QQQQAWpBfUF/IAJBABABbGprEAFsQQAgAkEDEAFsIAJBBBABbGsgAkEHQX5BARABakF+IAJBARABbEF+IAJBARABbGtrQX5BARABahABQQFsIAJBAEF8axABIAJBABABQX9sbGpqayACQQFBBBABQX9rQQEgAkEAEAFsQQFBBRABa2tBASACQQAQAWxqEAEgAkEBEAFBf2xsIAJqIAJBARABQQJsIAIgAkECEAFBfWxBfSACQQIQAWxrQQRqEAFsQX8gAkEAQX1rEAFsamsgAkF/QQMQAUEEahABQX8gAkEBEAFsbCACQQBBfCACQQAQAWxBfEEBEAFrIAJBABABQXxsIAJBBBABQXxsamtBeCACQQQQAUF8bGpqaxABIAJBARABQQBsbGogAkECQQIQAUECQQUQAWpBIkECQQEQAWtrEAFBAGxBAEEAIAJBARABbEF/ayACQQQQAUEAbCACQQQQAUEAbGprQQAgAkEEEAFsQQAgAkEEEAFsakEAIAJBARABbGtqa0EEQX4gAkEDEAFsakF+IAJBAxABbEF+IAJBBBABbGtrQX4gAkEDEAFsQX4gAkEEEAFsakF+IAJBAxABbGtrEAFra2pqIAJBAkEBIAJBAhABbGpBAUEDEAFBASACQQIQAWxrahABIAJBARABQX9sbEECIAJBARABbCACQQNBf0EEEAFqQX8gAkEBEAFsIAJBABABQX9sampBfyACQQEQAWwgAkEAEAFBf2xqaxABbGogAkEAQQQQAUF8a0EAQQIQAUEAQQQQAWpqEAEgAkECEAFBf2xsIAJBAEF9axABQX8gAkEBEAFsbGprQQEgAkEBQQEQASACQQEQAUEBbGtBASACQQAQAWxBfWtqQQEgAkEAEAFsQQEgAkEBEAFsa2sQAWxBAiACQQEQAWwgAkF/QQUQASACQQEQAUF/bGsgAkEBEAFBf2xBe2tqEAFsa0EBQX8gAkECEAFsIAJBAEEDEAFBAEECEAFqQQRBAEEEEAFqahABbGtrakEAQQFrQQFBARABQQFrQQFBAhABQQFBAxABamoQAUECIAJBARABbCACQQQQAWxqIAJBAEF9axABQX8gAkEBEAFsbEECQQQQASACQQQQAWxqayACQX1BBBABQX0gAkEBEAFsakGzf0F9IAJBBBABbGtqQX0gAkEBEAFsQX0gAkEEEAFsa2sQAUFvbEF/QQMQASACQQYgAkEDEAFBfmxqQX5BARABQX4gAkECEAFsamogAkEDEAFBfmwgAkECEAFBfmxqaxABbGsgAkEBEAFBf2wgAkF/QQEQAUF/IAJBARABbGpBfyACQQMQAWxBfyACQQEQAWxrakF/IAJBAxABbEF8amsQAWwgAkEBEAFBf2wgAkEAQTNBfUEEEAFrQX1BAxABa2sQAWxqamtqaiACQQEQAUF/bCACQQNBAEECEAFqEAFsakEAQQIQAUEAQQIQAWogAkEEEAFBAGxBAEEBEAFqakEAIAJBAxABbCACQQQQAUEAbGtBAEEDEAFBAWpqakEAQQEQAUEAIAJBAxABbGtqEAFB6JaAAWxBfiACQQQQAWwgAiACQQIQAUEEbEEBakEEIAJBAhABbEEEIAJBAhABbGprQQQgAkECEAFsahABbCACQQBBfUF+IAJBAxABbGpBfkEBEAFBfiACQQMQAWxqa2sQAUEAbGogAkEAQXlBfUEBEAFrQX1BARABa2sQASACQQQQAUF+bGwgAkEAQQIQASACQQIQAUEAbGpBfyACQQIQAUEAbGprEAEgAkEEEAFBf2xsamtBfEEDEAEgAkEAQX8gAkEEEAFsQX8gAkEEEAFsa0F/QQEQAUF+a2trEAFsQQBrIAJBAUECEAEgAkEDEAFBAWxqQX9BAUEBEAFqaiACQQMQAUEBbGsQAUF8IAJBABABbGwgAmpqaiACQQFBAhABQQFrQQFBBBABahABQXwgAkEDEAFsbCACQQBBfyACQQEQAWxBAGogAkEBEAFBf2xBf0EEEAFqa2sQASACQQAQAUF8bGxqQQEgAkEAQQMgAkECEAFsIAJBABABQQNsakEDIAJBAxABbEEBa2pBAyACQQMQAWxBAyACQQAQAWxqQQMgAkECEAFsamtrEAFsIAJBAxABQQFsIAJBACACQQAQAUEBbEEBIAJBABABbGtBAWtrEAFsampBACACQQAQAUEDbCACQQMQAUEDbGogAkEAEAFBA2xBAyACQQMQAWxqa0EAa2tBfUECEAFBfSACQQIQAWxqQQQgAkECEAFBfWxqaxABIAJBACACQQEQAWwgAkEBEAFBAGxrQX9BAEEDEAFraxABIAJBAxABQX9sbGpBwAAgAkF/IAJBARABbCACQQEQAUF/bGtBf2sQAWxBACACQQEQAWxramtrQX8gAkEDEAFsIAJBAkF/QQUQAWoQAWwgAiACQQQQAUEAbEF/ayACQQQQAUEAbGsQAUEBIAJBAxABbGxrQX9BBRABIAJBACACQQMQAUF9bEF9QQQQAWtBfSACQQMQAWxBsH9qa2sQAWwgAkEAQX8gAkEAEAFBf2xrQX8gAkEAEAFsamsQAUF/IAJBBBABbGxraiACQQBBARABIAJBAhABQQBsa0EAIAJBABABbCACQQIQAUEAbGpqQQAgAkEAEAFsQX9qaxABIAJBAxABQXxsbGtrQX1BAxABQX0gAkEEEAFsa0F9QQUQAUF9QQQQAWpqQX1BAhABQX1BBBABakF9QQUQASACQQQQAUF9bGpqakGofWsQAUHPqwVsa2prbLJBAEHAt+AbIAJBABABQQBBBBABbEF/QQMQASACQQBBAEEBEAFqQQBBAhABahABbGsgAiACQQQQAUEAbEECakEAIAJBBBABbGsQAUF/IAJBABABbGxBBCACQQQQAWwgAkECEAFsamogAkEAQX5rEAFBBCACQQQQAWxsQX4gAkEEEAFsIAJBAkECEAFBAkEDEAFqIAJBAhABQQJsQXRrayACQQIQAUECbGoQAWxqIAJBACACQQMQAUEAbEEAIAJBABABbGsgAkEAEAFBAGxBACACQQMQAWxrakEAamsQAUF/QQMQAWwgAkEAQQEgAkEBEAFsQQJrIAJBABABQQFsQQEgAkEAEAFsa2sgAkEBEAFBAWxraxABQQFBBRABbGpqayACQQBBAyACQQIQAWxBAyACQQIQAWxqIAJBAhABQQNsQQJqa0EDIAJBAhABbGtrEAFBGmwgAkEAQQBBf0EDEAFrIAJBAxABQX9sQX9BAhABamsgAkEDEAFBf2xqaxABQQBBARABbGogAkEAQX5BAEEBEAFraxABQQEgAkEBEAFsbEF/QQIQASACQQEQAUF/bGpBf0EBEAFBAWtqIAJBARABQX9sa0EDQQQQAUHGfmpBA0EEEAFBA0EDEAFqahABamogAiACQQFBARABIAJBARABQQFsa0EBQQEgAkEBEAFsa2sQAUF/bGpBAEF/IAJBABABbCACQQBBAxABIAJBBBABQQBsayACQQQQAUEAbEECamoQAWxqa2pqIAJBAEF+axABQQJsIAJBABABQQJsayACQQBBACACQQQQAWxrQQBBAxABIAJBBBABQQBsampBACACQQIQAWwgAkECEAFBAGxraxABQX9BAhABbCACQX9BBBABQX5qIAJBARABQX9sQX9BAhABamogAkEBEAFBf2xrEAFBf0EEEAFsampBfUEDEAEgAkEAQQEQAUEAQQQQAWpBACACQQEQAWwgAkEBEAFBAGxra0ECahABbEF9IAJBACACQQMQAWxBACACQQMQAWxrQQBBAxABQX5rahABbGsgAkEAQX8gAkECEAFsIAJBAhABQX9sayACQQMQAUF/bEECamsgAkEDEAFBf2xqaxABQQFBARABbEEAIAJBBBABQQFsIAJBBBABQQFsa0F+QQFBBBABamtrIAJBAxABQX9sIAJBAxABQX9sa0F/QQEQASACQQMQAUF/bGtqQQNBfyACQQMQAWxqahABa2trQX9BAhABIAJBAEF+QQBBBRABayACQQEQAUEAbEEAQQQQAWtqIAJBARABQQBsa2sQAWwgAkF+IAJBBBABbCACQQQQAUF+bGtBfkEDEAFBfiACQQIQAWxqakF+IAJBAhABbEF4amsQAUF/bGpB/3cgAkECQQUQAUEeayACQQQQAUECbEECIAJBBBABbGtqEAFsQX9BBRABIAJBAEEAaxABbGprQQRBBRABIAJBfiACQQEQAWxBfiACQQEQAWxrQX5BARABQQRqahABbCACQQAgAkEAEAFBAGxqQQAgAkEAEAFsaxABQX9sayACQQBBAGsQASACQQQQAUF+bGwgAkEBEAFBAWwgAkF/QQUQAUF9axABbGtra2trQQEgAkEAEAFsQQEgAkEDEAFsa0EBIAJBABABbEEBIAJBBBABbGtrQQFBBBABQQFBBRABaiACQQMQAUEBbEEBQQIQAWpqakEBQQQQAUEBIAJBBBABbGtBAmtqEAFsQYCwpKYCIAJBBBABQXxsIAJBZEECQQUQAWpBAiACQQIQAWxBAiACQQIQAWxrahABbEF/QQIQASACQX5BARABQX5BBBABakEKaxABbGsgAkEDEAFBfiACQQMQAWxsQQAgAkEAQcdnQXtBBRABa2sQAWxraiACQQEQAUF+bCACQX9BBBABQQJqEAFsIAJBsn9BA0EEEAFqQQMgAkEAEAFsQQMgAkEAEAFsa2ogAkEEEAFBA2wgAkEEEAFBA2xrahABQX4gAkEDEAFsbGsgAkEAIAJBAxABQX9sQQBrQX8gAkEDEAFsa2sQAUEAbEF/QQMQASACQQQQAWxra2pBACACQQQQASACQQAQAUEAbGxqIAJBAEGSfkF9QQIQAWtBfSACQQQQAWxBfUEFEAFqa0F9IAJBBBABbGprEAEgAkEAEAFBAGxsIAIgAkEEEAFBAGxBACACQQQQAWxrQQAgAkEBEAFsQQAgAkEBEAFsa2pBfCACQQQQAUEAbGsgAkEEEAFBAGxqaxABIAJBBBABQX9sbGtrIAJBf0EBEAEgAkEAEAFBf2xqIAJBABABQX9sQX9BAxABa2tBfmsQAUF+QQQQAWxBACACQQIgAkEEEAFsIAJBBBABQQJsa0ECQQUQAUECQQMQAWpqQVtqEAFsa0EBIAIgAkEEEAFBB2wgAkEEEAFBB2xrQQRqEAFsIAIgAkEDEAFBAWwgAkEDEAFBAWxqIAJBAxABQQFsQQEgAkEAEAFsa2tBASACQQAQAWxBAGogAkEDEAFBAWxqaxABQX4gAkECEAFsbGtra2ogAkEDEAFBfUEBEAFsQXwgAkEEEAFsIAJBAEF8axABbGogAkEAQQEgAkEBEAFsQQNrIAJBARABQQFsa2sQASACQQEQAUF+bGxBfiACIAJBARABQXpsIAJBARABQXpsa0F8axABbGpqQWIgAkEDEAFsQX8gAkECEAFsIAJBBBABbGpBfyACQQQQAWwgAkEAIAJBAxABQX1sQQRrQX0gAkEDEAFsa2sQAWwgAkEDQQBBAxABahABQX1BAxABbGprayACIAJBAEEAQX8gAkEAEAFsa0F/IAJBABABbGprEAFBcGxrQX9BAhABIAJBAEF8axABbCACQQIQAUF/bCACQQNBAhABQQVrEAFsamsgAkECEAFBfmwgAkEAQQBrEAFsQQAgAkEAIAJBABABbEEAIAJBABABbGtBACACQQAQAWxBACACQQAQAWxrakF8QQBBAxABa2sQAWxramtrIAJBAxABQQJsIAJBABABQQJsa0ECIAJBARABbEECIAJBABABbGtrQQJBAhABQRJrQQIgAkEDEAFsIAJBARABQQJsa2tqQQJBBBABahABbGpB5NwCQQAgAkEAQQAgAkEEEAFBfmxqIAJBBBABQX5sa2sQAUEAbEF/IAJBAEEBIAJBAhABbEEDayACQQIQAUEBbEEBQQQQAWpraxABbGogAkEBQQEQAUEBIAJBARABbGpBASACQQEQAWxBAUEEEAFra0ECahABIAJBBBABQX9sbEEAamogAiACQQVBARABQX9qEAFBfyACQQQQAWxsakF/QQUQASACQX5BBRABIAJBAxABQX5sayACQQMQAUF+bEFga2oQAWwgAkEAQXxrEAFBAGxqamtBAEEAIAJBARABbEEAIAJBBBABbGogAkEEEAFBAGxBACACQQEQAWxqa0F/axABQQAgAkEDEAFBfmxBfkEFEAFrQX4gAkEDEAFsQWBra2tBAxABakEBIAJBAEF+IAJBAhABbEF+QQQQAWtBfkEFEAFBcGtrQX4gAkECEAFsa2sQAWwgAkF4QQMQAUH8e2sQAUF/QQIQAWxrakF/IAJBARABbCACQQAgAkEBEAFBBWxBBGsgAkEBEAFBBWxraxABbEF/IAJBARABbCACQQBBACACQQAQAWxBBGtBACACQQAQAWxBACACQQMQAWxqa0EAIAJBAxABbGprEAFsa2pra0F+QQUQAUFZayACQQIQAUF+bEF+QQEQAWpqQX4gAkEBEAFsIAJBARABQX5sayACQQIQAUF+bGtqEAFsIAJBAEEBQQIgAkECEAFsakECQQIQAUECIAJBAhABbGpraxABQQJBAhABbCACQX9BBRABQQRqEAFBAkEEEAFsakEAQQFrQQIQASACQQAgAkEEEAFBAGxBACACQQQQAWxrQQFraxABQX9sampBASACayACQX9BAxABQQFqQX8gAkEAEAFsQX9BBBABa2tBfyACQQAQAWxqEAEgAkEDEAFBAGxsIAJBAxABQQBsIAJBAEEAQQFBAxABayACQQEQAUEBbCACQQEQAUEBbGtraxABbGtqa0F+IAJBBBABbCACQX5BBBABQX5BAxABakF+IAJBAxABbCACQQMQAUF+bGtrQQdrEAFsIAJBAxABQX9BARABbGpBfyACQQEgAkEDEAFBfGxqQXwgAkEDEAFsaxABbCACQQBBAxABQQAgAkEDEAFsa0EAIAJBAxABbCACQQMQAUEAbGtrQQFBACACQQMQAWxqahABIAJBAxABQQBsbGpqQX5BBRABQX4gAkEBEAFsakF+IAJBAhABbEF+IAJBAhABbGtqQX4gAkEBEAFsQWFqayACQQMQAUEBbEF/a0EBQQUQASACQQMQAUEBbGtqQQFBAhABahABIAIgAkEDEAFBAGxBACACQQIQAWxqQQBBBRABQQAgAkECEAFsa2ogAkEDEAFBAGxBAWtrEAFBACACQQMQAWxsakEVIAJBACACQQAQAUF/bCACQQAQAUF/bGtBA2trEAFsQQAgAkEFQQUQAUEFQQQQAWpBox1BBSACQQAQAWxqayACQQAQAUEFbGoQAWxqa2trQX9BBEEBEAFBBEEFEAFqQQRBBRABQf5vamoQASACQQQQAUF+bCACQQAgAkEDEAFBAWxBf2ogAkEDEAFBAWxraxABbGpqQcAGQXxBBBABakF8QQMQASACQQEQAUF8bGpqIAJBARABQXxsQXxBBRABa2sQAUGA4PnxfGxqa2uylSIDvEGAgICAeHFBAXcgA7xB/////wdxIABqIQAgAndBNXhyIQEgAkEASwRAIAJBAWshAgwBBQsLIAELJgEBf0EBIQIDQCABQQBLBEAgAUEBayEBIAIgAGwhAgwBBQsLIAIL\",\"AGFzbQEAAAABBgFgAX8BfwMCAQAHCAEEaGFzaAAACjMBMQAgAEGerZmWBUG+9anOeGxrQY2Z7rECQZqArd8DakGlx8PVA0Gu8o3KeWpraiAAags=\",\"AGFzbQEAAAABBgFgAX8BfwMCAQAHCAEEaGFzaAAACgkBBwAgtMAAIABqCw==\",\"AGFzbQEAAAABBgFgAX8BfwMCAQAHCAEEaGFzaAAACgwBCgAgACAAayAAags=\",\"AGFzbQEAAAABBgFgAX8BfwMCAQAHCAEEaGFzaAAACj4BPABBtrau7gVBgs3N73tsQdurofl6QYfCiPN6ampBtPbMt3lB3ZH1hAVsQc6M1qN5QaPf1eUCbGxsEI0Sags=\"]",
//     "poa": "[\"square\",-20,40,5,0.5967586,0.40514696]",
//     "utils": {}
// }
// process.argv[3] = "env.js"
// process.argv[4] = 'C:\\Users\\ADMINI~1\\AppData\\Local\\Temp\\reese84\\2026-01-06\\ya3JUJj7_source.js'

;(async () => {

    let data = {};
    if (process.argv.length === 5) {
        // 4个参数的情况: node script arg1 arg2 arg3 arg4
        data = JSON.parse(process.argv[2] ?? "{}");
        // data = process.argv[2]

        // 处理 env.js 路径
        let envPath = process.argv[3];
        if (envPath === 'env.js') {
            envPath = './env.js';
        }

        // 处理 source_code 路径
        let sourceCodePath = process.argv[4];

        // 在Windows上将绝对路径转换为file:// URL
        if (/^[a-zA-Z]:/.test(envPath)) {
            envPath = 'file:///' + envPath.replace(/\\/g, '/');
        }

        if (/^[a-zA-Z]:/.test(sourceCodePath)) {
            sourceCodePath = 'file:///' + sourceCodePath.replace(/\\/g, '/');
        }

        // 使用动态导入代替 require 来支持绝对路径
        const envModule = await import(envPath);

        // 对于 source_code 文件，同样使用动态导入
        const sourceCodeModule = await import(sourceCodePath);
    } else {
        data = JSON.parse(process.argv[2] ?? "{}");
        const env = require('./env.js');
        const source_code = require('./ux_source_code.js');
    }

    const res = await getToken(data);
    console.log(JSON.stringify(res));
})();
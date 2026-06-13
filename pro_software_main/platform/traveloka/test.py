import requests
import json

headers = {
    "accept": "*/*",
    "accept-language": "zh-CN,zh;q=0.9",
    "cache-control": "no-cache",
    "content-type": "application/json",
    "fpr-search-id": "c769b716-f5ed-4ffd-8a21-a024af41dfa7",
    "origin": "https://www.traveloka.com",
    "pragma": "no-cache",
    "priority": "u=1, i",
    "referer": "https://www.traveloka.com/zh-en/flight/fullsearch?ap=KUL.CGK&dt=28-04-2026.NA&ps=1.0.0&sc=ECONOMY",
    "sec-ch-ua": "\"Google Chrome\";v=\"147\", \"Not.A/Brand\";v=\"8\", \"Chromium\";v=\"147\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "t-a-v": "262362",
    "tv-clientsessionid": "T1-web.01KPM814MYX4RAD7N5RK1ZWKNZ",
    "tv-country": "EN",
    "tv-currency": "USD",
    "tv-language": "zh_EN",
    "tv-mcc-id": "01KPM860Z79F1GDH6ERTYMDF3S",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
    "www-app-version": "release_webfpr_20260410-5249ff21e7",
    "x-client-interface": "desktop",
    "x-did": "MDFLUDg1TTdXRE03UUVQQkRZNjZSR0tQRFQ=",
    "x-domain": "flight",
    "x-route-prefix": "zh-en"
}
cookies = {
    "countryCode": "CN",
    "_gcl_au": "1.1.1160091244.1776243319",
    "_fwb": "52oOmZneCJkm0NS7qu1z7r.1776243319386",
    "_yjsu_yjad": "1776243320.3922f877-52db-496d-83ef-53aedc461200",
    "_cs_ex": "1760605804",
    "_cs_c": "1",
    "_kmpid": "km|traveloka.com|1776243320370|a260a1d2-e091-4211-946d-07160c33224a",
    "_ly_su": "1776243320.3922f877-52db-496d-83ef-53aedc461200",
    "tv-repeat-visit": "true",
    "tv_cs": "1",
    "tv_user": "{\"authorizationLevel\":100,\"id\":null}",
    "_fbp": "fb.1.1776252549542.211510397431567033",
    "selectedCurrency": "USD",
    "selectedLocale": "zh_EN",
    "clientSessionId": "T1-web.01KPM814MYX4RAD7N5RK1ZWKNZ",
    "tv_mcc_id": "01KPM860Z79F1GDH6ERTYMDF3S",
    "amp_f4354c": "hDXa6HxZb9FmwSCpajKMwN...1jmk815k3.1jmk87k2b.0.3.3",
    "__rtbh.lid": "%7B%22eventType%22%3A%22lid%22%2C%22id%22%3A%22200D5tSW1SQHB6nypiwe%22%2C%22expiryDate%22%3A%222027-04-20T01%3A31%3A47.077Z%22%7D",
    "wcs_bt": "s_2cb982ada97c:1776648708",
    "tvs": "qgdHX7GvehrD9XH5a3S4PXWKx93/3Xi103f/kPpnhg1IQez7AjqOPow88qqCMiL7CqvJjpn5Z2svD8QZzAmUN07gmFQkK2qgsdbWEYgFfB5uk0fUx7sD+NMcK9CmgVocrii3pNJ2kgG/MGUmzAKhwmCIB1NXpx+g05VnrVlNT1r5u09yAru40JsnILlCW/AxYafdloOqt/5N/FsO10o2oqOCiPJp7VYkhfEQzJ2zRD5mU46DtglFDfvPDl2iuGVCg43qby0ICwtMQsEEYY/mJ063CCJo+Z+R9n/X0FgUdFdWi6NKpEDgL3xVNnQjLp40FhrkmWFU4Pn0+ElScsbvvTdAlhWnvtaY2TT/eB3a75rebnifJg2HT8UU61dJRfWwtlRuiw/68paw1k/a/RDKHUpZV2T15yMMd21+w1TN+HJ78mjYJ3PYOP5V/vu5NeQg3WGlnSOcmvWmaBAeRxrpnumaURC0pEZeeQCe7188J/C6CG27OJSUuklXWI0BIrNRCFnqYYpMSCRL8yPQAXFPMQ==",
    "tv_lt": "1776648716305",
    "_ga": "GA1.2.1895942586.1776243319",
    "_gid": "GA1.2.1572394413.1776648719",
    "_rdt_uuid": "1776243321621.6a8db01e-baea-4517-9ea1-b623e8b2c05a",
    "cto_bundle": "mZy5SF94JTJCR2hWQWJUeEpuNXJrWG8wV09NMVczaHY5OW9vZ3k5RkpmdkhON056cFlYUmZDeGptaDBpMFNGcSUyQnpiS3M3MHB4aThkZjR2SXBzeVNIbTR4SFpPOFZndXB2dnphd1IzaWpkajhaYkR1MXJlcXNRdEN6b3Z2UTJjNkhRdGgyaUo2cG92RnRlY2w3OUd4aWwxSEUxdWJBJTNEJTNE",
    "aws-waf-token": "02d47139-05e7-4a20-9e63-a7430cd562ae:AAoAlyIQiPEZAAAA:ffMq+wZY5/0PHOW/diiO/38BwQVmbYD3vRTxsTQEI++nvCT4Xas2KsDr2YEJSFIxBOu7bImSqtg2zchzKMs2qG3xqsA0eRB0ONG2QFcIdqF2+ccSh7D9wSMz1mGgsIMf8+fyYZC8RQGEEqTZ92Ere3w02KWmdVF4+ojo0el/o5NJj81/AD6scsj7sNi1lOnLWTDTiQ==",
    "exp_variant_flight_frontend_exp_web": "CONTROL",
    "exp_variant_fl_fe_summary_tray_web": "CONTROL",
    "exp_variant_fl_bundle_web": "CONTROL",
    "amp_1a5adb": "sCyooH6GEhXm-MhgLZYjsK...1jmk815jv.1jmk8ocbv.h4.3.h7",
    "tvl": "qgdHX7GvehrD9XH5a3S4PUiOJGezXQ9yizVaSxTklwrLYY64AE4apiD1qmHRGaV8gGAQoV6xR5wi1hxtboYegx0JoHbuxL9J5IDMykh7yrkDV+tDU0tOQZDC0wf5Bz7Ih8SGYm0D03zEW7S7g02l9zkAPbkMGQ6AJj+0Bs51j2e0MMaTDsWptWptt2M5Wp0rK3cggQZqqnZJsLSM6VaTpRpOpWbMFIiPI5X34T4yHIR8xvofinXdjqSVBrsBkdqjIDx4jONonUtV8qxL3YxiggCPf0WP9iafEYygDGKwI0TM0WMA1zSky7I1/5su3gOqdS9tWf7mWT83ZhVyepfeOmrnUOFeBd5X1C8MIt1Bvxxc5Ug2tbzFWGv4zq0oJIw+xbVWc9mUJC6U6r8wkx04c+4CDTx/jJt5ZXoEQTwGFtmsBqzEGLwe3QJEWK6atmQKtUI0OnbOC/FwlVW2PoN091hITXwKUFrWecfEMJGschQ/f3e/1+gtKWtOy+1dewlib7QeDq7U3MOrpqtbiQOlC5UF6IEMclGMvtdbudeGbc8=",
    "sen_t": "Adt8GUJImUUy83yn99j9N4SGFPEI68psa8AbA+76merISfRsd55vsxgl+6C5KWGrKvCjTsWMn+8tA3rYuWLjNmXi7S2VPTKXyPxpr5Yd1qE0UzKt0qyDU9svVQ==",
    "_ga_RSRSMMBH0X": "GS2.1.s1776648492$o11$g1$t1776649256$j60$l0$h1948901421",
    "tvo": "L2FwaS92MS90dmxrL2V2ZW50cw==",
    "datadome": "wEk6EHuzWqwV1CYK8sjJlxI3SJPBw9q3julDnRcHAlYJk44qHMXQph4d6XL~GfleWbAn7ztI4PkwJHg2kIbESZCQ3xiJMPp0kqZqvFvvUp0WAUbXjw4y5E4zKqgnaycL",
    "_dd_s": "rum=0&expire=1776650157673&logs=1&id=056e86f5-0940-4591-a29e-7f0a769eefbd&created=1776648491693",
    "exp_variant_fl_autocomplete_revamp_web": "X_N_A",
    "exp_variant_flight_fe_prefetch_experiment_web": "X_N_A"
}
url = "https://www.traveloka.com/api/v2/flight/search/initial"
data = {
    "fields": [],
    "data": {
        "tripType": "ONE_WAY",
        "seatPublishedClass": "ECONOMY",
        "journeys": [
            {
                "originCode": "KUL",
                "destinationCode": "CGK",
                "departureDate": "2026-04-28"
            }
        ],
        "journeyIndex": 0,
        "selectedFlights": [],
        "numSeats": {
            "numAdults": 1,
            "numChildren": 0,
            "numInfants": 0
        },
        "searchId": "c769b716-f5ed-4ffd-8a21-a024af41dfa7",
        "currency": "USD",
        "additionalData": {
            "utmId": None,
            "utmSource": None,
            "utmIdMarketing": None,
            "pageName": "SEARCH_RESULT",
            "searchSource": "ONE_WAY",
            "visitId": "1d66515b-9144-4c94-83ad-211c05b10be9",
            "usePromoFinder": True,
            "useDateFlow": False,
            "isBreakSmartCombo": False,
            "prefetchFlag": False
        },
        "filter": {
            "standAlone": True
        },
        "inventoryPricingDisplayType": "INDEPENDENT",
        "sharedFlights": [],
        "trackingMap": {}
    },
    "clientInterface": "desktop"
}
data = json.dumps(data, separators=(',', ':'))
response = requests.post(url, headers=headers, cookies=cookies, data=data, verify=False,
                         proxies={"https": "http://127.0.0.1:9000", "http": "http://127.0.0.1:9000"})

print(response.text)
print(response)

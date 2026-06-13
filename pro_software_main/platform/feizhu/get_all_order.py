import requests
from urllib.parse import quote

headers = {
    "User-Agent": "MTOPSDK%2F3.1.1.7+%28Android%3B9%3BXiaomi%3B23127PN0CC%29+DeviceType%28Phone%29",
    "Connection": "Keep-Alive",
    "Accept-Encoding": "gzip",
    "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
    "referer": "fliggy://flutter_view/fbuy_order_list/list_page",
    "x-sgext": "JBKxn4YE1Ns7vwh0I56LIp%2BAr4GqibyCrYKph7yCrIK8kq6GqYOtgqaAroa8ga2F%2BoGvga%2BFrISnia2H%2FpKsgquSrpKvgbyBr4GokqySrpKskq6SrJKtkq6Sr5KthKaSqZKvkq%2BSr5Kvkq%2BSr5KvkrzUvIG8gbyGr9WogvySr4Gvga%2BSr5Kt1f6Sr5K8gryAvIG8grzL3vqwkq%2BSv4Crhb%2BAq4Y%3D",
    "b-fpt": "abfpt.guide153(8f39a080e585959c)abfpt.guide165(78ad31caa09adfb8)abfpt.guide176(c07e67ac61e2e684)abfpt.ndlp(382eb61a26384873)abfpt.guide174(c97df528644cf371)home_user_status(nolocation)",
    "x-sign": "azCJEK002xAAIOS1z6df0C3AmtcQYPSw6aV0JnyHT0po9tSh%2FmRXflpS9JlAc%2BcFTU2s3yIZm%2BZ3%2BtC8t8IoDFsd4iMksOSw5NDksO",
    "x-sid": "111bf24632422d3b719fcf223befd3e8",
    "x-uid": "395533949",
    "x-nettype": "WIFI",
    "x-pv": "6.3",
    "x-disastergrd": "",
    "x-features": "27",
    "x-app-conf-v": "0",
    "x-mini-wua": "amARzXrtEIAlSSJTT5%2BfSzgBQqu3bAb3TJzE7lOTkZwDvsTdPGTwiWPJXvbLaRKu0EQ1AEZgdGLqW%2BfuqJ8GYVZcdvTFX5A8udXxpcUcdM6yBvD1PvaUk6k00XiBOIeo72w6ueIsoTK5GpVSKAQYhyAb82b4ZiLWX9MreHkQeIaSS9g%3D%3D",
    "content-type": "application/x-www-form-urlencoded;charset=UTF-8",
    "warehousecode": "%7B%22pageType%22%3A%22native%22%2C%22spm%22%3A%22181.8947523%22%2C%22spmUrl%22%3A%22181.8844147.order_center.myorders%22%7D",
    "x-t": "1762242744",
    "x-bx-version": "6.6.230703",
    "f-refer": "mtop",
    "x-extdata": "openappkey%3DDEFAULT_AUTH",
    "x-ttid": "231200%40travel_android_9.10.37.105",
    "x-app-ver": "9.10.37",
    "x-c-traceid": "aQlZ0LvU5FIDACDcNokAPgje17622427444730333132366",
    "a-orange-dq": "appKey=12663307&appVersion=9.10.37&clientAppIndexVersion=1120251104145800288",
    "fliggy-nick": quote("天下天神"),
    "x-ua": "null_AliApp(LX/9.10.37.105)",
    "x-umt": "xGMBEa1LPOvuIQKaTDA7Wp%2FUhvxql%2FVp",
    "x-utdid": "aQlZ0LvU5FIDACDcNokAPgje",
    "c-launch-info": "0,0,1762242744471,1762239115910,1",
    "fliggy-uid": "395533949",
    "x-appkey": "12663307",
    "x-falco-id": "6d7TfL2T",
    "x-devid": "AvO3N67M9We3nzUdtzX1FbDklj6RPSm9fusaRTTtBgXt"
}
cookies = {
    "unb": "395533949",
    "sn": "",
    "uc3": "id2=UNky7T2YOpt%2F&lg2=Vq8l%2BKCLz3%2F65A%3D%3D&vt3=F8dD2kv%2F0RLQ0Iw7CcU%3D&nk2=r7kpTKphzdY%3D",
    "uc1": "cookie21=VFC%2FuZ9ajCbF8%2BYBpbBdiw%3D%3D&cookie15=W5iHLLyFOGW7aA%3D%3D&existShop=false&cookie14=UoYY4dvaUd6%2F3Q%3D%3D",
    "csg": "3568b3c3",
    "lgc": "%5Cu5929%5Cu4E0B%5Cu5929%5Cu795E",
    "cancelledSubSites": "empty",
    "t": "e14c86e92d86ef4bcb077bb941403212",
    "cookie17": "UNky7T2YOpt%2F",
    "dnk": "%5Cu5929%5Cu4E0B%5Cu5929%5Cu795E",
    "skt": "7b0bf716b7c50a7e",
    "munb": "395533949",
    "cookie2": "111bf24632422d3b719fcf223befd3e8",
    "uc4": "nk4=0%40rVtT4Mcj%2F1iXnMdKRb4%2F7TjMYA%3D%3D&id4=0%40Ug44U9op%2FhArRBLKMlHkEGfeaDs%3D",
    "tracknick": "%5Cu5929%5Cu4E0B%5Cu5929%5Cu795E",
    "_cc_": "VT5L2FSpdA%3D%3D",
    "ti": "",
    "sg": "%E7%A5%9E9d",
    "_l_g_": "Ug%3D%3D",
    "_nk_": "%5Cu5929%5Cu4E0B%5Cu5929%5Cu795E",
    "cookie1": "AnPABdCP%2Bf7lVGFTDX6jqIcFDhfKc9bXMY81FCxF72A%3D",
    "_tb_token_": "f03b74bbb3eb3",
    "sgcookie": "W100ZGZ97KvP4lB7285qmoHHUcrtuREFRQSVTKqHIHmn3w%2F%2F4hT0yVSTE3C8EOwxVuhVhmpqF41sBLbhpMk3xzycuoS4teHez81V1sl9yq2Nr42pIegVzy1nLr4OI%2BsTOESK",
    "imewweoriw": "36mjNzkxfmW8fI6z4Xb2owlkwTG3pat81NgU0Kt7YiI%3D",
    "WAPFDFDTGFG": "%2B4cMKKP%2B8PI%2BuVD9aWaqOHnPuQa%2BIDk%3D",
    "_w_tb_nick": "%E5%A4%A9%E4%B8%8B%E5%A4%A9%E7%A5%9E",
    "ockeqeudmj": "u7hQX88%3D",
    "_fli_barHeight": "24",
    "_fli_titleHeight": "66",
    "_fli_screenDix": "2.0833333333333335",
    "tfstk": "g2YsVqj23eSSFY-RfZlUVCv8wMQZTXurkS1vZIUaMNQ9hrdkUZRw7FuAH99CDroG7i_Xp98NQC7OlIdcKr52bZJCDCXCbCJqsZwXUsWAMtQ9MZ9JFPW9uNPMxLR87FoGur_GoZHrU4uPsCbckTLXjgWM9BfxT1LtMuNcoZHrL4uysCbDCCOp4FdKOs5YWtpA6wIdK_1OkOIYpkCRptQvHKdKOsXdHZQvHBhCi9BAkZdV_y1LGTRsZ214NTo5nCBQkrLKPG6W6ozYke11flAOdlE9R1s1Fi6J3HYyNILNR3wxl6xJKMpBpYEPB3APJ9pYCkA15FKffEM0JtKR4EaPFdkTcoXTk66rOXZ0mSsAsyS_HrlNX6fnUXGQ0FjOt66rOXZ0mGChOTlIOoqc."
}

url = "https://acs.m.taobao.com/gw/mtop.trip.fliggytm.order.querylist/1.0/"

req_data = "wua=Vj2j_Oab6bi5P0AnCmy%2Bb0m7u5mQz%2BcOqveC25IbmpnAztWcsPK2ClQXcOsFyWyJuhJnYWkkCvNqMoAz1iqR54jVaywiRBl5bpt6nXMhQEHqmuGIzETtEIpSc9Wv5GpHODmqeQq5mIv5xpTy4KK4ii8Qbt0MPmDJgBKV5kX%2B5IYU517B870p024LW1DmCJWqtd5xPkWxMcZgqWesDenvYkUXEsVNipjib87qYUNGCA2MIUwRtM09EEho80x6a%2FAvFpmlhjaT%2FTKEmlBT%2BbrBf%2BJLSlmUsz%2B3aJBkJLMwbC3RI30dcbh141W1bZptZmSmQ%2BVcCiD7HhJlV4OYIy7zkyW3v7Yt%2Fd%2BlSm2X7D7F42Zz3PAw%3D&data=%7B%22bizType%22%3A%22%22%2C%22bizCodes%22%3A%22%22%2C%22pageSize%22%3A%2210%22%2C%22orderStatus%22%3A%22ALL%22%2C%22params%22%3A%22%7B%5C%22pageSource%5C%22%3A%5C%22userCenter%5C%22%2C%5C%22positionSpms%5C%22%3A%5C%22attention%5C%22%2C%5C%22spm%5C%22%3A%5C%22181.8947523%5C%22%2C%5C%22orderStatus%5C%22%3A%5C%22ALL%5C%22%2C%5C%22extParams%5C%22%3A%7B%5C%22pushOpened%5C%22%3Atrue%7D%2C%5C%22new_style_version%5C%22%3A%5C%2220250410%5C%22%2C%5C%22bizType%5C%22%3A%5C%22%5C%22%7D%22%2C%22t-app-ver%22%3A%229.10.37.105%22%2C%22pageNum%22%3A%221%22%2C%22h5%22%3A%22false%22%2C%22commonField%22%3A%22%22%2C%22outSource%22%3A%22%22%2C%22sortType%22%3A%22%22%2C%22orginData%22%3A%22false%22%2C%22keyword%22%3A%22%22%2C%22showSecondBuy%22%3A%22false%22%2C%22bookType%22%3A%22%22%7D&type=originaljson"

response = requests.post(url, headers=headers, cookies=cookies, data=req_data,
                         proxies=None, timeout=10,
                         verify=False)

print(response.text)
print(response)

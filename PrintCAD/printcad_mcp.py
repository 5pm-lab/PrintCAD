"""PrintCAD's static, read-only operation guide. JSON-RPC over stdio."""
import json
import sys

GUIDE = {
    "分析":"印刷→モデル分析・干渉チェック・2部品を再配置。便利→表示設定で初級・標準・上級を選択。便利→次の加工、プロンプト集、操作履歴、別版を保存。失敗時はAI相談の修正で依頼。",
    "印刷の準備":"自動分割に丸ダボ・角ダボ・磁石穴、分割STL出力。肉厚チェックは面の部分測定。",
    "画像":"作成→画像から作る→輪郭を立体化（幅指定のスケッチ押出）、写真の浮き彫り（明暗で高さを指定）。",
    "テンプレート":"作成→規格スペーサー、平座金、ベアリングホルダー、仕切りトレー、積み重ね箱、工具スタンド、L字金具、取付プレート、パイプ固定具、基板用ボス、電池トレー。これらは手動操作。",

    "ケースと蓋": "作成→ケースと蓋。外幅、外奥行、本体高さ、肉厚・蓋厚、片側すき間。内幅と内奥行は外寸−肉厚×2、内高は本体高さ−肉厚。蓋のリブは肉厚分だけ内側に入る。標準編集ではケース寸法のPrintCAD欄を変更。",
    "四角柱": "作成→四角柱で横幅、奥行、高さ。基本形状は左上の寸法をクリックかドラッグ。空洞化で上面を開口。面を伸縮は四角柱の面を選ぶ。",
    "穴": "水平な面を選び加工→貫通穴かネジ通し穴。立体中心からのXY。ねじ山は作らない。磁石穴は上面中心基準で深さ指定。",
    "仕上げ": "辺を選んで角丸か面取り。水平な上面で文字入れ、負の高さなら彫り込み。Ctrlで2つ選択し定規で最短距離。",
    "配置": "配置→移動、回転、複製、等間隔複製、円形複製。Ctrlで2個選び位置合わせ。くり抜きは先の立体から後の立体を引く。",
    "印刷": "FCStdで編集用保存。完成した立体を選択し印刷→STL出力またはBambu Studio。180 mm立方の範囲とスライス結果を確認。PLA、A1 mini想定。"
}

def answer(request):
    method = request.get("method")
    if "id" not in request:
        return
    result = {"jsonrpc":"2.0","id":request["id"]}
    params = request.get("params",{})
    if method=="initialize":
        version = params.get("protocolVersion")
        if version not in ("2024-11-05","2025-03-26","2025-06-18","2025-11-25"):
            version = "2025-06-18"
        data = {"protocolVersion":version,"capabilities":{"tools":{}},
                "serverInfo":{"name":"printcad-guide","version":"0.9.2"}}
    elif method=="ping":
        data = {}
    elif method=="tools/list":
        data = {"tools":[{"name":"printcad_guide","description":"PrintCADの実際の操作名と寸法の決め方",
            "inputSchema":{"type":"object","properties":{},"additionalProperties":False},
            "annotations":{"readOnlyHint":True,"openWorldHint":False}}]}
    elif method=="tools/call" and params.get("name")=="printcad_guide":
        data = {"content":[{"type":"text","text":"\n".join(GUIDE.values())}]}
    else:
        result["error"] = {"code":-32601,"message":"Unknown method or tool"}
        return result
    result["result"] = data
    return result

if __name__=="__main__":
    for line in sys.stdin.buffer:
        try:
            reply = answer(json.loads(line))
        except (ValueError,TypeError,AttributeError):
            reply = {"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if reply:
            print(json.dumps(reply),flush=True)




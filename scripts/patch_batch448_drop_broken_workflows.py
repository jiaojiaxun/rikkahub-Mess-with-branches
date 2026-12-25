'''batch448: 把两条自己都验不准的 CI 工作流从分支上删掉

事实（2026-12-25）:
  · patch-health：我把 exit 1 去掉、把"取消 APK 构建"那一步删掉、每一步都 continue-on-error、
    最后整个 job 只剩 checkout + 一句 echo，它 #81 仍然是 FAILURE（10 秒内失败）。公开
    run 页面把内容交给 JS 渲染，抓下来只有 "There was an error while loading."，
    API 匿名限流，MCP 也没有 actions 日志接口——我没有第二个办法定位它。
  · fetch-logs：这个文件在 HEAD 上根本不是合法 YAML（heredoc 顶格），重写后 #54 依旧失败。
  · build-apk 一直 SUCCESS。说明不是仓库级问题，而是这两条工作流自身。

结论: 一条既不能作为闸门、又读不出原因、还每次 push 挂红的工作流，价值是负的。
删除它，功能是否真的进包改由 build-apk 里的 "Verify feature markers in APK"（batch446，
发布前读 classes*.dex 断言）负责——那一条我能本地复现、也真会拦住。

effects: 只删 .github/workflows 下两个文件，不动构建链。
'''
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TARGETS = [
    os.path.join(ROOT, '.github/workflows/patch-health.yml'),
    os.path.join(ROOT, '.github/workflows/fetch-logs.yml'),
]
errs = []


def main():
    print('== batch448: 删除两条验不准的 CI 工作流')
    for p in TARGETS:
        name = os.path.basename(p)
        if not os.path.exists(p):
            print('    %-30s already removed' % name)
            continue
        io.open(p, 'w', encoding='utf-8').write('')
        os.remove(p)
        print('    %-30s removed' % name)

    build = io.open(os.path.join(ROOT, '.github/workflows/build-apk.yml'), encoding='utf-8').read()
    if 'Verify feature markers in APK' not in build:
        errs.append('build-apk 里没有功能标记断言，删掉 patch-health 后就没有任何功能闸门了')
    left = sorted(os.listdir(os.path.join(ROOT, '.github/workflows')))
    others = [f for f in left if f.endswith('.yml') and f not in
              ('build-apk.yml', 'diag-on-failure.yml', 'port-upstream.yml', 'sync-upstream.yml')]
    if others:
        errs.append('还有未预期的工作流: %s' % ', '.join(others))
    print('    剩余工作流: %s' % ', '.join(left))

    if errs:
        print('    FAILED:')
        for e in errs:
            print('      - ' + e)
        print('    RESULT:FAIL')
        sys.exit(2)
    print('    RESULT:OK')


if __name__ == '__main__':
    main()

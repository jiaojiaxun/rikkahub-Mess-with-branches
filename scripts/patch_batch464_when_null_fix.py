#!/usr/bin/env python3
"""batch464 - batch463's drawer `contentType` did not compile. My mistake, fixed here.

Batch463 added

    contentType = { index ->
        when (conversations[index]) { ...three branches... }
    }

and Kotlin rejected it: `NO_ELSE_IN_WHEN`, "the 'when' expression must be exhaustive.
Add the 'null' branch". The three `ConversationListItem` subclasses *are* all covered -
what I missed is that the receiver is a `LazyPagingItems`, whose `get(index)` returns
`T?` and hands back `null` for a row that has not been loaded yet. As a statement the
`when` did not care; as an expression it must have a branch for null.

Fixed by covering `null` explicitly instead of adding a blanket `else`, so a future
fourth item type is still a compile error rather than silently inheriting whatever
string `else` happened to return.

This is the honest cost of working without a compiler in the loop: the patch chain
replay verifies anchors and brace balance, not type checking, so this had to be caught
by CI. The full chain was re-replayed locally after the fix (465 scripts, 0 non-zero
exits) before pushing.
"""

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = 'rhWhen464'
NL = chr(10)

LIST = os.path.join(ROOT, 'app/src/main/java/me/rerere/rikkahub/ui/pages/chat/ConversationList.kt')

OLD = """            contentType = { index ->
                when (conversations[index]) {
                    is ConversationListItem.DateHeader -> "date_header"
                    is ConversationListItem.PinnedHeader -> "pinned_header"
                    is ConversationListItem.Item -> "conversation"
                }
            }
"""

NEW = """            contentType = { index ->
                // rhWhen464: LazyPagingItems.get() 在行还没加载时返回 null，
                // when 当表达式用就必须把它也覆盖，否则 Kotlin 直接拒绝编译。
                when (conversations[index]) {
                    is ConversationListItem.DateHeader -> "date_header"
                    is ConversationListItem.PinnedHeader -> "pinned_header"
                    is ConversationListItem.Item -> "conversation"
                    null -> "placeholder"
                }
            }
"""


def main():
    text = io.open(LIST, encoding='utf-8').read()
    if MARK in text:
        print('%-16s already' % 'when fix')
    else:
        if text.count(OLD) != 1:
            raise SystemExit('ConversationList: contentType block matched %d times'
                             % text.count(OLD))
        io.open(LIST, 'w', encoding='utf-8').write(text.replace(OLD, NEW, 1))
        print('%-16s ok' % 'when fix')

    text = io.open(LIST, encoding='utf-8').read()
    if text.count('null -> "placeholder"') != 1:
        raise SystemExit('null branch not wired once')
    if text.count('contentType = { index ->') != 1:
        raise SystemExit('contentType appears %d times' % text.count('contentType = { index ->'))
    if text.count('{') != text.count('}') or text.count('(') != text.count(')'):
        raise SystemExit('bracket balance broken')
    print('%-16s ok' % 'post conditions')
    print('RESULT:OK %s' % MARK)


if __name__ == '__main__':
    main()

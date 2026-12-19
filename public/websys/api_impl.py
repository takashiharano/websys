#==============================================================================
# Web System - API Implementation
# Copyright 2020 Takashi Harano
# Released under the MIT License
#==============================================================================
import os
import websysconf
import util

util.append_system_path(__file__, './bin')
import common
import logger
import usermgr
import groupmgr
import sessionmgr
import authmgr

import websys

#----------------------------------------------------------
# syslog
#----------------------------------------------------------
def cmd_syslog(context):
    status = 'OK'
    if context.is_authorized() and context.is_admin():
        p_n = websys.get_request_param('n')
        n = 30
        if p_n is not None:
            try:
                n = int(p_n)
            except:
                pass
        n = n * (-1)
        log_list = logger.get_system_log()[n:]
    else:
        status = 'NO_PRIVILEGE'
        log_list = None

    websys.send_result_json(status, body=log_list)

#----------------------------------------------------------
# login
# ?id=ID&pw=HASH(pw + uid)
#----------------------------------------------------------
def cmd_login(context):
    id = websys.get_request_param('id')
    pw = websys.get_request_param('pw')
    result = websys.login(context, id, pw)

    cookies = []
    cookie = websys.build_cookie_for_clear('ts')
    cookies.append({'Set-Cookie': cookie})

    websys.send_result_json(result['status'], body=result['body'], http_headers=cookies)

#----------------------------------------------------------
# logout
# ?sid=SID (prior)
# ?uid=UID
#----------------------------------------------------------
def cmd_logout(context):
    p_sid = websys.get_request_param('sid')
    if p_sid is None:
        p_uid = websys.get_request_param('uid')
    else:
        p_uid = None

    status = 'OK'
    current_sid = context.get_session_id()

    target_sid = None
    if p_sid is None and p_uid is None:
        target_sid = current_sid
    elif p_sid is not None:
        target_sid = p_sid

    self_logout = False
    try:
        if websys.get_request_param('all') == 'true':
            self_logout = all_logout(context, current_sid)
        elif target_sid is not None:
            # current session or specified sid
            self_logout = logout_by_sid(context, current_sid, target_sid)
        elif p_uid is not None:
            # all sessions of the user
            self_logout = logout_by_uid(context, p_uid)
    except Exception as e:
        status = str(e)

    if p_sid is None and p_uid is None:
        self_logout = True

    headers = None
    if self_logout:
        context.set_session_info(None)
        context.set_user_info(None)
        context.set_authenticated(False)
        context.set_authorized(False)
        context.set_timestamp(None)
        if context.get_auth_type() != 'bearer':
            headers = websys.build_logout_cookies()

    cb_url = websys.get_request_param('url')
    res_body = {
        'url': cb_url
    }
    websys.send_result_json(status, body=res_body, http_headers=headers)

# Logout by SID
def logout_by_sid(context, current_sid, sid):
    self_logout = False
    if not (context.is_authorized() and context.has_permission('sysadmin')):
        current_uid = context.get_user_id()
        target_session_info = sessionmgr.get_session_info(sid)
        if target_session_info is None:
            return False
        elif target_session_info['uid'] != current_uid:
            raise Exception('FORBIDDEN')

    cleared_session = authmgr.logout(sid)
    if cleared_session is None:
        raise Exception('SESSION_NOT_FOUND')

    if sid == current_sid:
        self_logout = True
    return self_logout

# Logout by UID
@common.synchronized
def logout_by_uid(context, uid):
    self_logout = False
    current_uid = context.get_user_id()
    if uid == current_uid:
        self_logout = True
    else:
        if not (context.is_authorized() and context.has_permission('sysadmin')):
            raise Exception('FORBIDDEN')

    i = sessionmgr.clear_user_sessions(uid)
    if i == 0:
        raise Exception('NOT_LOGGED_IN')

    return self_logout

# ALL Logout
def all_logout(context, current_sid, self_logout=False):
    if not (context.is_authorized() and context.has_permission('sysadmin')):
        raise Exception('FORBIDDEN')

    sessions = sessionmgr.get_all_sessions_info()
    for sid in sessions:
        if self_logout or sid != current_sid:
            logout_by_sid(context, current_sid, sid)

    return self_logout

#----------------------------------------------------------
# auth
#----------------------------------------------------------
def cmd_auth(context):
    status = 'FORBIDDEN'
    if context.is_authorized():
        status = 'OK'
    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# session
#----------------------------------------------------------
def cmd_session(context):
    status = 'OK'
    session_info = context.get_session_info()
    p_userinfo = websys.get_request_param('userinfo')

    if session_info is not None and p_userinfo == 'true':
        user_info = context.get_user_info()
        session_info['userinfo'] = user_info

    websys.send_result_json(status, body=session_info)

#----------------------------------------------------------
# sessions
#----------------------------------------------------------
def cmd_sessions(context):
    status = 'OK'
    sessions = []
    if context.authorized:
        all = websys.get_request_param('all')
        if all is None:
            sessions = get_current_user_sessions(context)
        else:
            if context.has_permission('sysadmin'):
                all_sessions = sessionmgr.get_all_sessions_info()
                for sid in all_sessions:
                    _session = all_sessions[sid]
                    session = sessionmgr.get_public_session_info(_session)
                    sessions.append(session)
            else:
                sessions = get_current_user_sessions(context)
    websys.send_result_json(status, body=sessions)

#----------------------------------------------------------
# user
# uid=UID
#----------------------------------------------------------
def cmd_user(context):
    status = 'OK'
    user_info = None
    uid = websys.get_request_param('uid')
    is_sysadmin = context.is_authorized() and context.has_permission('sysadmin')
    w_note = is_sysadmin and websys.get_request_param('w_note') == '1'

    if uid is None:
        sid = context.get_session_id()
        if sid is None:
            status = 'NOT_LOGGED_IN'
        else:
            user_info = context.get_user_info()
    else:
        current_uid = context.get_user_id()
        if current_uid is None:
            status = 'FORBIDDEN'
        else:
            if uid == current_uid:
                user_info = usermgr.get_user_info(uid, w_note=w_note)
            else:
                if is_sysadmin:
                    user_info = usermgr.get_user_info(uid, w_note=w_note)
                    if user_info is None:
                        status = 'FAILED'
                else:
                    status = 'FORBIDDEN'

    websys.send_result_json(status, body=user_info)

#----------------------------------------------------------
# users
#----------------------------------------------------------
def cmd_users(context):
    if not context.is_authorized():
        on_auth_error()
        return

    if context.has_permission('sysadmin'):
        status = 'OK'
        user_list = usermgr.get_all_user_info()
    else:
        status = 'FORBIDDEN'
        user_list = None

    websys.send_result_json(status, body=user_list)

#----------------------------------------------------------
# add a user
#----------------------------------------------------------
def cmd_useradd(context):
    if not context.is_authorized():
        on_auth_error()
        return

    status = 'ERROR'
    if not context.has_permission('sysadmin'):
        websys.send_result_json('FORBIDDEN', body=None)
        return

    uid = websys.get_request_param('uid')
    full_name = websys.get_request_param('full_name')
    native_name = websys.get_request_param('native_name')
    kana_name = websys.get_request_param('kana_name')
    localized_name = websys.get_request_param('localized_name')
    email = websys.get_request_param('email')
    pw = websys.get_request_param('pw')
    p_admin = websys.get_request_param('is_admin')
    p_groups = websys.get_request_param('groups', '')
    p_privileges = websys.get_request_param('privileges')
    info1 = websys.get_request_param('info1', '')
    info2 = websys.get_request_param('info2', '')
    info3 = websys.get_request_param('info3', '')
    p_flags = websys.get_request_param('flags')
    memo = websys.get_request_param('memo', '')
    note = websys.get_request_param('note', '')

    if uid is None:
        websys.send_result_json('ERR_UID', body=None)
        return

    if pw is None:
        websys.send_result_json('ERR_PW', body=None)
        return
    pw_hash = util.hash(pw, websysconf.HASH_ALGORITHM)

    if full_name is None:
        full_name = uid

    if native_name is None:
        native_name = full_name

    is_admin = False
    if p_admin is not None:
        is_admin = p_admin == 'true'

    groups = ''
    if p_groups is not None:
        groups = p_groups
        groups = util.replace(groups, r'\s{2,}', ' ')
        groups = groups.strip()

    privileges = ''
    if p_privileges is not None:
        privileges = p_privileges
        privileges = util.replace(privileges, r'\s{2,}', ' ')
        privileges = privileges.strip()

    if p_flags == '':
        p_flags = None

    user_info = context.get_user_info()
    operator_full_name = user_info['full_name']

    try:
        usermgr.add_user(uid, pw_hash, full_name=full_name, native_name=native_name, kana_name=kana_name, localized_name=localized_name, email=email, is_admin=is_admin, groups=groups, privileges=privileges, info1=info1, info2=info2, info3=info3, flags=p_flags, memo=memo, note=note, operator_full_name=operator_full_name)
        logger.write_event_log(context, 'ADD_USER', 'OK', 'target=' + uid)
        status = 'OK'
    except Exception as e:
        status = 'ERR:' + str(e)

    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# mod a user
#----------------------------------------------------------
def cmd_usermod(context):
    if not context.is_authorized():
        on_auth_error()
        return

    uid = websys.get_request_param('uid')

    user_info = context.get_user_info()
    if not context.has_permission('sysadmin'):
        if uid != user_info['uid']:
            websys.send_result_json('FORBIDDEN', body=None)
            return

    if uid is None:
        websys.send_result_json('ERR_UID', body=None)
        return

    full_name = websys.get_request_param('full_name')
    native_name = websys.get_request_param('native_name')
    kana_name = websys.get_request_param('kana_name')
    localized_name = websys.get_request_param('localized_name')
    email = websys.get_request_param('email')

    pw = websys.get_request_param('pw')
    pw_hash = None
    if pw is not None:
        pw_hash = util.hash(pw, websysconf.HASH_ALGORITHM)

    is_admin = None
    groups = None
    a_group = None
    r_group = None
    privileges = None
    a_privileges = None
    r_privileges = None
    info1 = None
    info2 = None
    info3 = None
    u_flags = None
    memo = None
    note = None

    if context.has_permission('sysadmin'):
        p_admin = websys.get_request_param('is_admin')
        if p_admin is not None:
            is_admin = p_admin == 'true'

        p_groups = websys.get_request_param('groups')
        if p_groups is not None:
            groups = p_groups
            groups = util.replace(groups, r'\s{2,}', ' ')
            groups = groups.strip()

        a_group = _get_optional_param_by_list('a_group')
        r_group = _get_optional_param_by_list('r_group')

        p_privileges = websys.get_request_param('privileges')
        if p_privileges is not None:
            privileges = p_privileges
            privileges = util.replace(privileges, r'\s{2,}', ' ')
            privileges = privileges.strip()

        a_privileges = _get_optional_param_by_list('a_privileges')
        r_privileges = _get_optional_param_by_list('r_privileges')
        info1 = websys.get_request_param('info1')
        info2 = websys.get_request_param('info2')
        info3 = websys.get_request_param('info3')
        memo = websys.get_request_param('memo')
        note = websys.get_request_param('note')

        p_flags = websys.get_request_param('flags')
        if p_flags is not None:
            u_flags = p_flags

    operator_full_name = user_info['full_name']

    try:
        usermgr.modify_user(uid, pw_hash, full_name=full_name, native_name=native_name, kana_name=kana_name, localized_name=localized_name, email=email, is_admin=is_admin, groups=groups, a_group=a_group, r_group=r_group, privileges=privileges, a_privileges=a_privileges, r_privileges=r_privileges, info1=info1, info2=info2, info3=info3, flags=u_flags, memo=memo, note=note, operator_full_name=operator_full_name)
        logger.write_event_log(context, 'MOD_USER', 'OK', 'target=' + uid)
        status = 'OK'
    except Exception as e:
        status = 'ERR:' + str(e)

    websys.send_result_json(status, body=None)

def _get_optional_param_by_list(key):
    p_value = websys.get_request_param(key)
    param_list = None
    if p_value is not None:
        p_value = p_value.strip()
        p_value = util.replace(p_value, r'\s{2,}', ' ')
        param_list = p_value.split(' ')
        if len(param_list) == 1 and param_list[0] == '':
            param_list = None
    return param_list

#----------------------------------------------------------
# Change password
#----------------------------------------------------------
def cmd_passwd(context):
    if not context.is_authenticated():
        on_auth_error()
        return

    uid = websys.get_request_param('uid')

    user_info = context.get_user_info()
    if not context.has_permission('sysadmin'):
        if uid != user_info['uid']:
            websys.send_result_json('FORBIDDEN', body=None)
            return

    if uid is None:
        websys.send_result_json('ERR_UID', body=None)
        return

    pw = websys.get_request_param('pw')
    if pw is None or pw == '':
        websys.send_result_json('ERR_PW', body=None)
        return

    if is_blacklisted_password(uid, pw):
        websys.send_result_json('ERR_PW_BLACKLISTED', body=None)
        return

    pw_hash = util.hash(pw, websysconf.HASH_ALGORITHM)

    own_uid = context.get_user_id()
    target = 'self' if uid == own_uid else uid

    operator_full_name = user_info['full_name']

    try:
        usermgr.modify_user(uid, pw_hash, chg_pw=True, operator_full_name=operator_full_name)

        if uid == own_uid:
            current_sid = context.get_session_id()
            common.synchronized(sessionmgr.clear_user_sessions)(uid, except_sid=current_sid)

        status = 'OK'
        logger.write_event_log(context, 'CHG_PW', 'OK', 'target=' + target)
    except Exception as e:
        status = 'ERR_' + str(e)

    websys.send_result_json(status, body=None)

def is_blacklisted_password(uid, pw_hash):
    for blocked_pw in websysconf.PASSWORD_BLACKLIST:
        blocked_hash = util.hash(blocked_pw + uid, websysconf.HASH_ALGORITHM)
        if pw_hash == blocked_hash:
            return True
    return False

#----------------------------------------------------------
# userdel
# ?uid=UID
#----------------------------------------------------------
def cmd_userdel(context):
    if not context.is_authorized():
        on_auth_error()
        return

    status = 'ERROR'
    if context.has_permission('sysadmin'):
        uid = websys.get_request_param('uid')
        if uid is None:
            status = 'ERR_NO_UID'
        elif uid == context.get_user_id():
            status = 'ERR_CANNOT_DELETE_SELF'
        else:
            status = 'ERR_NO_SUCH_UID'
            try:
                deleted = usermgr.delete_user(uid)
                if deleted:
                    logger.write_event_log(context, 'DEL_USER', 'OK', 'target=' + uid)
                    status = 'OK'
            except Exception as e:
                status = 'ERR:' + str(e)
    else:
        status = 'FORBIDDEN'

    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# unlockuser
#----------------------------------------------------------
# ?uid=UID
#----------------------------------------------------------
def cmd_unlockuser(context):
    if not context.is_authorized():
        on_auth_error()
        return

    status = 'ERROR'
    if context.has_permission('sysadmin'):
        uid = websys.get_request_param('uid')
        if uid is None:
            status = 'ERR_NO_UID'
        else:
            try:
                usermgr.clear_login_failed(uid)
                logger.write_event_log(context, 'UNLOCK_USER', 'OK', 'target=' + uid)
                status = 'OK'
            except Exception as e:
                status = 'ERR:' + str(e)
    else:
        status = 'FORBIDDEN'

    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# group
# gid=GID
#----------------------------------------------------------
def cmd_group(context):
    status = 'OK'
    group_info = None
    gid = websys.get_request_param('gid')
    if gid is None:
        status = 'NO_GID'
    else:
        if context.is_authorized() and context.has_permission('sysadmin'):
            group_info = groupmgr.get_group_info(gid)
            if group_info is None:
                status = 'FAILED'
        else:
            status = 'FORBIDDEN'

    websys.send_result_json(status, body=group_info)

#----------------------------------------------------------
# add a group
#----------------------------------------------------------
def cmd_addgroup(context):
    if not context.is_authorized():
        on_auth_error()
        return

    status = 'ERROR'
    if not context.has_permission('sysadmin'):
        websys.send_result_json('FORBIDDEN', body=None)
        return

    gid = websys.get_request_param('gid')
    name = websys.get_request_param('name', '')
    p_privileges = websys.get_request_param('privileges')
    desc = websys.get_request_param('desc', '')

    if gid is None:
        websys.send_result_json('ERR_GID', body=None)
        return

    privileges = ''
    if p_privileges is not None:
        privileges = p_privileges
        privileges = util.replace(privileges, r'\s{2,}', ' ')
        privileges = privileges.strip()

    user_info = context.get_user_info()
    operator_full_name = user_info['full_name']

    try:
        groupmgr.add_group(gid, name=name, privileges=privileges, desc=desc, operator_full_name=operator_full_name)
        logger.write_event_log(context, 'ADD_GROUP', 'OK', 'gid=' + gid)
        status = 'OK'
    except Exception as e:
        status = 'ERR:' + str(e)

    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# mod a group
#----------------------------------------------------------
def cmd_modgroup(context):
    if not context.is_authorized():
        on_auth_error()
        return

    gid = websys.get_request_param('gid')

    if not context.has_permission('sysadmin'):
        websys.send_result_json('FORBIDDEN', body=None)
        return

    if gid is None:
        websys.send_result_json('ERR_NO_GID', body=None)
        return

    privileges = None
    a_privileges = None
    r_privileges = None
    desc = None

    name = websys.get_request_param('name')
    p_privileges = websys.get_request_param('privileges')
    if p_privileges is not None:
        privileges = p_privileges
        privileges = util.replace(privileges, r'\s{2,}', ' ')
        privileges = privileges.strip()

    a_privileges = _get_optional_param_by_list('a_privileges')
    r_privileges = _get_optional_param_by_list('r_privileges')

    desc = websys.get_request_param('desc')

    user_info = context.get_user_info()
    operator_full_name = user_info['full_name']

    try:
        groupmgr.modify_group(gid, name=name, privileges=privileges, a_privileges=a_privileges, r_privileges=r_privileges, desc=desc, operator_full_name=operator_full_name)
        logger.write_event_log(context, 'MOD_GROUP', 'OK', 'gid=' + gid)
        status = 'OK'
    except Exception as e:
        status = 'ERR:' + str(e)

    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# delgroup
# ?gid=GID
#----------------------------------------------------------
def cmd_delgroup(context):
    if not context.is_authorized():
        on_auth_error()
        return

    status = 'ERROR'
    if context.has_permission('sysadmin'):
        gid = websys.get_request_param('gid')
        if gid is None:
            status = 'ERR_NO_GID'
        else:
            status = 'ERR_NO_SUCH_GID'
            try:
                deleted = groupmgr.delete_group(gid)
                if deleted:
                    logger.write_event_log(context, 'DEL_GROUP', 'OK', 'gid=' + gid)
                    status = 'OK'
            except Exception as e:
                status = 'ERR:' + str(e)
    else:
        status = 'FORBIDDEN'

    websys.send_result_json(status, body=None)

#----------------------------------------------------------
# hello
#----------------------------------------------------------
def cmd_hello(context):
    status = 'OK'
    msg = None

    q = websys.get_request_param('q')
    if q is None:
        msg = 'Hello, World!'
    else:
        if not context.is_authorized():
            on_auth_error()
            return

        if context.has_permission('sysadmin'):
            msg = 'Hello, ' + q
        else:
            msg = 'Hi!'

    websys.send_result_json(status, body=msg)

#------------------------------------------------------------------------------
#----------------------------------------------------------
# On auth error
#----------------------------------------------------------
def on_auth_error():
    obj = {'status': 'AUTH_ERROR'}
    websys.send_response(obj, 'application/json')

#----------------------------------------------------------
# Get current user's sessions
#----------------------------------------------------------
def get_current_user_sessions(context):
    uid = context.get_user_id()
    sessions = sessionmgr.get_user_sessions(uid)

    if sessions is None:
        return None

    for sid in sessions:
        sessions[sid] = sessionmgr.get_public_session_info(sessions[sid])

    return sessions

def preprocess(context):
    status = context.get_status()
    if status != 'OK':
        websys.send_result_json(status)
        return True

    if context.get_auth_type() != 'bearer':
        method = os.environ.get('REQUEST_METHOD', '')
        if method != 'POST':
            websys.send_result_json('FORBIDDEN')
            return True

    return False

#----------------------------------------------------------
# main
#----------------------------------------------------------
def main():
    context = websys.on_access()

    if preprocess(context):
        return

    cmd = websys.get_request_param('cmd')
    if cmd is None:
        websys.send_result_json('ERR_NO_CMD_SPECIFIED', body=cmd)
        return

    func_name = 'cmd_' + cmd
    g = globals()
    if func_name in g:
        g[func_name](context)
    else:
        websys.send_result_json('ERR_CMD_NOT_FOUND', body=cmd)

#==============================================================================
# Web System - API Implementation for the System Manager Screen
# Copyright 2023 Takashi Harano
# Released under the MIT License
#==============================================================================
import os
import sys

ROOT_PATH = '../../'

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))
import websysconf
import util
import websys

util.append_system_path(__file__, ROOT_PATH + 'websys/bin')
import usermgr
import groupmgr
import sessionmgr

DATA_DIR = util.get_relative_path(__file__, '../../../private/websys/')
GROUPS_DATA_FILE_PATH = DATA_DIR + 'groups.json'

#------------------------------------------------------------------------------
# Returns None if the value is not found.
def get_request_param(key, default=None):
    return websys.get_request_param(key, default=default)

def get_request_param_as_int(key):
    return websys.get_request_param_as_int(key)

def send_result_json(status, body=None):
    websys.send_result_json(status, body)

def send_error_text(msg):
    b = msg.encode()
    util.send_as_file(b, filename='error.txt')

def proc_on_forbidden():
    send_result_json('FORBIDDEN')

#------------------------------------------------------------------------------
def proc_get_user_list(context):
    if not context.has_permission('sysadmin'):
        websys.send_result_json('FORBIDDEN', body=None)
        return
    user_dict = usermgr.get_all_user_info(True)
    websys.send_result_json('OK', body=user_dict)

#------------------------------------------------------------------------------
def proc_get_session_list(context):
    if not context.has_permission('sysadmin'):
        websys.send_result_json('FORBIDDEN', body=None)
        return

    sessions = get_sorted_session_list()

    p_logs = get_request_param('logs')
    if p_logs == '1':
        p_offset = get_request_param_as_int('offset')
        timeline_logs = get_timeline_logs_by_session(sessions, p_offset)

        for i in range(len(sessions)):
            session = sessions[i]
            sid = session['sid']

            if sid in timeline_logs:
                logs = timeline_logs[sid]
            else:
                logs = []

            session['timeline_log'] = logs

    websys.send_result_json('OK', body=sessions)

def get_timeline_logs_by_session(sessions, target_offset):
    now = util.now()

    tm = now - util.DAY * target_offset
    mn_timestamp = util.get_midnight_timestamp(tm)
    target_from = mn_timestamp
    target_to = mn_timestamp + util.DAY

    users = {}
    for i in range(len(sessions)):
        session = sessions[i]
        uid = session['uid']
        users[uid] = 1

    # {
    #   sid: [
    #     {'time': time, 'info': info},
    #     {'time': time, 'info': info},
    #     ...
    #   ],
    #   ...
    # }
    timeline_logs_by_session = {}
    for uid in users:
        logs = sessionmgr.get_user_timeline_log(uid)
        for i in range(len(logs)):
            line = logs[i]
            values = sessionmgr.get_timeline_log_field_values(line)
            sid = values['sid']
            if sid not in timeline_logs_by_session:
                timeline_logs_by_session[sid] = []
            time = values['time']
            info = values['info']
            data = {
                'time': time,
                'info': info
            }

            if target_from <= time and time < target_to:
                timeline_logs_by_session[sid].append(data)

    return timeline_logs_by_session

# [
#  {
#   "sid": "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
#   "uid": "root",
#   "time": 1234567890.123456,
#   "tz": "+0900",
#   "addr": "::1",
#   "host": "hostname",
#   "ua": "Mozilla/5.0",
#   "user_full_name": "John Doe",
#   "c_time": 1234567890.123456,
#   "c_tz": "+0900",
#   "c_addr": "::1",
#   "c_host": "hostname",
#   "c_ua": "Mozilla/5.0",
#   "token_details": {
#     "access": {
#       "iat": 1796432400,
#       "exp": 1796518800
#     },
#     "refresh": {
#       "iat": 1796432400,
#       "exp": 1799024400
#     }
#   }
#  },
#  ...
# ]
def get_sorted_session_list():
    sessions = sessionmgr.get_all_sessions_info()
    users = usermgr.get_all_user_info()

    new_list = []
    for sid in sessions:
        _session = sessions[sid]
        session = sessionmgr.get_public_session_info(_session)
        tokens = _session.get('tokens')
        if tokens is not None:
            session['token_details'] = build_token_details(tokens)
        uid = session['uid']
        user_full_name = _get_user_full_name(users, uid)
        session['user_full_name'] = user_full_name
        new_list.append(session)

    new_list.sort(key=lambda session: session['time'], reverse=True)

    return new_list

def build_token_details(tokens):
    access = tokens['access']
    refresh = tokens['refresh'][-1]
    token_details = {
        'access': {
            'iat': access.get('iat'),
            'exp': access['exp']
        },
        'refresh': {
            'iat': refresh.get('iat'),
            'exp': refresh['exp']
        }
    }
    return token_details

def _get_user_full_name(users, uid):
    if uid in users:
        user = users[uid]
        return user['full_name']
    return ''

#------------------------------------------------------------------------------
def proc_get_group_list(context):
    group_list = groupmgr.get_group_list()
    result = {
        'group_list': group_list
    }
    websys.send_result_json('OK', result)

#------------------------------------------------------------------------------
def proc_api(context, act):
    func_name = 'proc_' + act
    g = globals()
    if func_name in g:
        g[func_name](context)
    else:
        websys.send_result_json('PROC_NOT_FOUND:' + act, None)

#------------------------------------------------------------------------------
def main():
    context = websys.on_access()
    act = get_request_param('act')
    if context.is_authorized():
        if context.has_permission('sysadmin'):
            proc_api(context, act)
            return
    proc_on_forbidden()

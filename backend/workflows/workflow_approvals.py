"""Owner-scoped, immutable delivery approvals. Never retry an uncertain send."""
import json
import re
from uuid import uuid4
from database.database_backend import database_session, execute, fetch_one
from workflows.data_mapper import map_parameters
from workflows.visual_workflow_routes import now

KINDS = {"email", "telegram"}


def init_approval_schema(conn):
    execute(conn, """
        CREATE TABLE IF NOT EXISTS visual_workflow_approvals (
            id TEXT PRIMARY KEY,
            run_id TEXT NOT NULL REFERENCES visual_workflow_runs(id) ON DELETE CASCADE,
            node_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','sending','sent','rejected','unconfirmed')),
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(run_id,node_id)
        )
    """)
    execute(conn, "CREATE INDEX IF NOT EXISTS idx_visual_approvals_run ON visual_workflow_approvals(run_id,status)")


def validate_delivery(kind, config):
    # Missing configuration is the safe legacy default. Automatic is an explicit opt-in.
    mode = config.get('delivery_mode','approval')
    if mode not in ('approval','automatic'):
        raise ValueError('Invalid delivery mode.')
    if mode == 'automatic' and kind == 'email' and '{{' in str(config.get('recipient','')):
        raise ValueError('Automatic email requires fixed recipients, not input mappings.')
    if config.get('attachment','none') not in ('none','pdf'):
        raise ValueError('Unsupported attachment format.')
    if kind == 'telegram' and config.get('attachment','none') != 'none':
        raise ValueError('Telegram attachment delivery is not enabled in this version.')
    keys = ('recipient','subject','message') if kind == 'email' else ('message',)
    for key in keys:
        value = config.get(key,'')
        maximum = 50000 if kind == 'email' and key == 'message' else 4000
        optional = kind == 'email' and key in ('subject','message')
        if not isinstance(value,str) or (not optional and not value.strip()) or len(value)>maximum:
            raise ValueError('Enter valid '+key+'.')


def destination(conn, uid, kind):
    if kind == 'email':
        row = fetch_one(conn, 'SELECT email FROM email_connections WHERE user_id=:uid', {'uid':uid})
    else:
        row = fetch_one(conn, 'SELECT bot_id,chat_id FROM telegram_links WHERE user_id=:uid', {'uid':uid})
    if not row:
        raise ValueError('Connect your '+kind+' account first.')
    return row


def automatic_delivery_allowed(conn,uid,kind):
    # Honor the user's existing automatic Telegram delivery preference.
    if kind == 'telegram':
        row=fetch_one(conn,'SELECT enabled FROM telegram_delivery_preferences WHERE user_id=:uid',{'uid':uid})
        if not row or row['enabled'] != 1:
            raise ValueError('Enable automatic Telegram delivery in your account settings first.')


class DeliveryInputError(ValueError):
    """Only fixed, user-safe messages may be exposed by the run route."""


def prepare(conn, uid, run_id, node, previous):
    kind, config = node['node_type'], node['config']
    validate_delivery(kind,config)
    def mapped(key, maximum=4000):
        try:
            value = map_parameters(config.get(key,''),previous)
        except ValueError:
            raise DeliveryInputError('Email input mapping could not be resolved.' if kind == 'email' else 'Telegram input mapping could not be resolved.') from None
        if kind == 'email' and key == 'message' and isinstance(value,(dict,list)):
            value = json.dumps(value,ensure_ascii=False,allow_nan=False)
        if not isinstance(value,str) or not value.strip() or len(value)>maximum or '{{' in value:
            raise DeliveryInputError('Invalid resolved '+key+'.')
        return value
    if kind == 'email':
        from agents.gmail_service import normalize_recipients
        data = previous.get('answer',previous) if isinstance(previous,dict) else previous
        if config.get('attachment') == 'pdf' and (not config.get('message','').strip() or config.get('message','').strip() == '{{input}}'):
            message = 'Please find the generated PDF report attached.\n\nRegards,\nAgentic Nexus'
        elif config.get('message','').strip():
            message = mapped('message',50000)
        else:
            value = data.get('body',data.get('message',data)) if isinstance(data,dict) else data
            if isinstance(value,(dict,list)) and value:
                value = json.dumps(value,ensure_ascii=False,allow_nan=False)
            if not isinstance(value,str) or not value.strip():
                raise DeliveryInputError('Previous node has no email message.')
            if len(value)>50000:
                raise DeliveryInputError('Email message exceeds 50000 characters.')
            message = value
        if config.get('subject','').strip():
            subject = mapped('subject',200)
        else:
            candidate = data.get('subject','') if isinstance(data,dict) else ''
            if not candidate and isinstance(previous,dict):
                candidate = previous.get('query','')
            subject = ' '.join(candidate.split())[:200] if isinstance(candidate,str) else ''
            if not subject or '{{' in subject:
                subject = 'Agentic Nexus workflow result'
        if len(subject)>200 or '\r' in subject or '\n' in subject:
            raise DeliveryInputError('Invalid subject.')
        try:
            recipients = normalize_recipients([mapped('recipient')])
        except DeliveryInputError:
            raise
        except ValueError:
            raise DeliveryInputError('Enter a valid recipient email address.') from None
        try:
            account = destination(conn,uid,kind)
        except ValueError:
            raise DeliveryInputError('Connect your email account first.') from None
        payload = {'channel':kind,'destination':account,'message':message,'recipients':recipients,'subject':subject}
        if config.get('attachment') == 'pdf':
            doc = previous.get('document',{})
            row = fetch_one(conn, "SELECT id,filename,format,size_bytes FROM visual_workflow_documents WHERE id=:id AND run_id=:run", {'id':doc.get('id'),'run':run_id})
            if not row or row['format']!='pdf':
                raise DeliveryInputError('Connect a PDF document node immediately before Email.')
            payload['document']=row
            if not config.get('message','').strip() or config.get('message','').strip() == '{{input}}':
                payload['message'] = 'Hello,\n\nPlease find attached the PDF report: ' + subject + '.\n\nRegards,\nAgentic Nexus'
    else:
        payload = {'channel':kind,'destination':destination(conn,uid,kind),'message':mapped('message')}
        if len(payload['message'].encode('utf-16-le'))//2>4096:
            raise ValueError('Telegram message exceeds 4096 UTF-16 units.')
    return payload


def create_approval(conn, run_id, node_id, payload):
    aid=uuid4().hex
    execute(conn,"""INSERT INTO visual_workflow_approvals(id,run_id,node_id,status,payload,created_at,updated_at)
        VALUES(:id,:run,:node,'pending',:payload,:stamp,:stamp)""",{'id':aid,'run':run_id,'node':node_id,'payload':json.dumps(payload,allow_nan=False),'stamp':now()})
    return {'id':aid, **payload}


def deliver(uid, run_id, payload):
    kind=payload['channel']
    with database_session(read_only=True) as conn:
        if payload.get('automatic') is True:
            automatic_delivery_allowed(conn,uid,kind)
        if destination(conn,uid,kind)!=payload['destination']:
            raise ValueError('Connected account changed.')
        if kind=='email':
            account=fetch_one(conn,'SELECT email,encrypted_credentials FROM email_connections WHERE user_id=:uid',{'uid':uid})
            if not account or account['email']!=payload['destination']['email']:
                raise ValueError('Gmail connection changed.')
            attachment=None
            if 'document' in payload:
                row=fetch_one(conn,"SELECT filename,format,content FROM visual_workflow_documents WHERE id=:id AND run_id=:run",{'id':payload['document']['id'],'run':run_id})
                if not row or row['format']!='pdf' or row['filename']!=payload['document']['filename']:
                    raise ValueError('Attachment changed.')
                attachment=(row['filename'],bytes(row['content']))
    if kind=='email':
        from agents.gmail_service import decrypt_credentials, send_gmail
        credentials=decrypt_credentials(account['encrypted_credentials'])
        result=send_gmail(credentials,account['email'],payload['recipients'],payload['subject'],payload['message'],attachment=attachment)
        mid=result.get('id')
        if not isinstance(mid,str) or not mid:
            raise RuntimeError('Missing delivery confirmation.')
    else:
        from notifications import telegram_service as service
        bot, chat = payload['destination']['bot_id'],payload['destination']['chat_id']
        if not service.telegram_enabled() or service.get_bot_info().get('id')!=bot:
            raise ValueError('Telegram bot changed or disabled.')
        with database_session(read_only=True) as conn:
            if destination(conn,uid,kind)!=payload['destination']:
                raise ValueError('Telegram account changed.')
        result=service.send_message(chat,payload['message'])
        mid=result.get('message_id')
        if type(mid) is not int:
            raise RuntimeError('Missing delivery confirmation.')
    return {'answer':{'status':'sent','channel':kind,'message_id':mid}}


if __name__=='__main__':
    from dotenv import load_dotenv
    from pathlib import Path
    load_dotenv(Path.cwd()/'.env',override=False)
    with database_session(write_lock=True) as conn:
        init_approval_schema(conn)
    print('SUCCESS: Workflow approval schema ready.')

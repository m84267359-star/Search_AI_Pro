from pathlib import Path
from datetime import datetime
import shutil

root = Path.cwd()
path = root / 'scheduler' / 'scheduler_engine.py'
source = r'''import json
import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from contextlib import closing
from threading import RLock
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.jobstores.base import JobLookupError
from .task_storage import connect, initialize_storage

log = logging.getLogger(__name__)

def build_trigger(kind, config, zone='Asia/Kolkata'):
    tz = ZoneInfo(zone)
    if not isinstance(config, dict):
        raise ValueError('Schedule config must be an object')
    if kind == 'once':
        dt = datetime.fromisoformat(config['run_at'])
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        return DateTrigger(run_date=dt, timezone=tz)
    if kind == 'interval':
        minutes = config['minutes']
        if type(minutes) is not int or not 15 <= minutes <= 10080:
            raise ValueError('Interval must be 15 to 10080 minutes')
        return IntervalTrigger(minutes=minutes, timezone=tz)
    if kind in ('daily', 'weekly'):
        hour, minute = config['hour'], config['minute']
        if type(hour) is not int or type(minute) is not int or not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError('Invalid schedule time')
        days = config['days'] if kind == 'weekly' else '*'
        if kind == 'weekly' and (not isinstance(days, str) or not days or any(d not in ('mon','tue','wed','thu','fri','sat','sun') for d in days.split(','))):
            raise ValueError('Use comma-separated weekday names')
        return CronTrigger(day_of_week=days, hour=hour, minute=minute, timezone=tz)
    raise ValueError('Unsupported schedule type')

class SchedulerEngine:
    # Start exactly one instance in a dedicated single-process scheduler service.
    def __init__(self, execute):
        self.execute = execute
        self.lock = RLock()
        self.scheduler = BackgroundScheduler(timezone=timezone.utc, job_defaults={'coalesce': True, 'max_instances': 1, 'misfire_grace_time': 60})

    def start(self):
        with self.lock:
            if self.scheduler.running:
                return
            initialize_storage()
            with closing(connect()) as c, c:
                c.execute("UPDATE scheduled_task_runs SET status='interrupted', finished_at=? WHERE status='running'", (datetime.now(timezone.utc).isoformat(),))
                tasks = [dict(r) for r in c.execute('SELECT * FROM scheduled_tasks WHERE enabled=1')]
            for task in tasks:
                try:
                    self.sync(task['user_id'], task['id'])
                except Exception:
                    log.exception('Invalid schedule for task %s', task['id'])
            self.scheduler.start()

    def sync(self, user_id, task_id):
        with self.lock:
            with closing(connect()) as c:
                row = c.execute('SELECT * FROM scheduled_tasks WHERE id=? AND user_id=?', (task_id,user_id)).fetchone()
            job_id = str(task_id)
            if row is None or not row['enabled']:
                try:
                    self.scheduler.remove_job(job_id)
                except JobLookupError:
                    pass
                return
            trigger = build_trigger(row['schedule_type'], json.loads(row['schedule_config']), row['timezone'])
            self.scheduler.add_job(self._run, trigger, id=job_id, args=[user_id,task_id], replace_existing=True)

    def _run(self, user_id, task_id):
        now = datetime.now(timezone.utc).isoformat()
        with closing(connect()) as c, c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM scheduled_tasks WHERE id=? AND user_id=? AND enabled=1', (task_id,user_id)).fetchone()
            if row is None or c.execute("SELECT 1 FROM scheduled_task_runs WHERE task_id=? AND status='running'", (task_id,)).fetchone():
                return
            run_id = c.execute("INSERT INTO scheduled_task_runs(task_id,status,started_at) VALUES (?,'running',?)", (task_id,now)).lastrowid
            if row['schedule_type'] == 'once':
                c.execute('UPDATE scheduled_tasks SET enabled=0,updated_at=? WHERE id=? AND user_id=?', (now,task_id,user_id))
        try:
            result = json.dumps(self.execute(dict(row)), ensure_ascii=False)[:100000]
            status, error = 'success', None
        except Exception:
            log.exception('Scheduled task %s failed', task_id)
            status, result, error = 'failed', None, 'Task execution failed; check server logs.'
        with closing(connect()) as c, c:
            c.execute('UPDATE scheduled_task_runs SET status=?,result=?,error=?,finished_at=? WHERE id=? AND task_id=?', (status,result,error,datetime.now(timezone.utc).isoformat(),run_id,task_id))

    def stop(self):
        with self.lock:
            if self.scheduler.running:
                self.scheduler.shutdown(wait=True)

if __name__ == '__main__':
    assert isinstance(build_trigger('once', {'run_at':'2099-01-01T10:00:00'}), DateTrigger)
    assert isinstance(build_trigger('interval', {'minutes':15}), IntervalTrigger)
    assert isinstance(build_trigger('daily', {'hour':9,'minute':0}), CronTrigger)
    assert isinstance(build_trigger('weekly', {'hour':9,'minute':0,'days':'mon,fri'}), CronTrigger)
    try:
        build_trigger('interval', {'minutes':1})
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid interval accepted')
    print('SUCCESS: Four schedule triggers and interval validation passed')
'''
if not (root/'app.py').is_file() or not path.is_file():
    raise SystemExit('Run from project root')
compile(source,str(path),'exec')
if path.read_text(encoding='utf-8-sig').strip() not in ('',source.strip()):
    raise SystemExit('Existing engine is not empty; refusing overwrite')
backup = root/'backups'/('before-scheduler-engine-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True)
shutil.copy2(path,backup/path.name)
path.write_text(source,encoding='utf-8')
print('SUCCESS: Scheduler engine installed')
print('Backup:',backup)

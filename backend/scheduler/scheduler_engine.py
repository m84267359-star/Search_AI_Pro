import json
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
                c.execute("UPDATE scheduled_task_runs SET status='interrupted', finished_at=:p0 WHERE status='running'", dict(zip(('p0',), (datetime.now(timezone.utc).isoformat(),), strict=True)))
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
                row = c.execute('SELECT * FROM scheduled_tasks WHERE id=:p0 AND user_id=:p1', dict(zip(('p0', 'p1'), (task_id, user_id), strict=True))).fetchone()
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
            c.begin_write()
            row = c.execute('SELECT * FROM scheduled_tasks WHERE id=:p0 AND user_id=:p1 AND enabled=1', dict(zip(('p0', 'p1'), (task_id, user_id), strict=True))).fetchone()
            if row is None or c.execute("SELECT 1 FROM scheduled_task_runs WHERE task_id=:p0 AND status='running'", dict(zip(('p0',), (task_id,), strict=True))).fetchone():
                return
            run_id = c.execute("INSERT INTO scheduled_task_runs(task_id,status,started_at) VALUES (:p0,'running',:p1) RETURNING id", dict(zip(('p0', 'p1'), (task_id, now), strict=True))).lastrowid
            if row['schedule_type'] == 'once':
                c.execute('UPDATE scheduled_tasks SET enabled=0,updated_at=:p0 WHERE id=:p1 AND user_id=:p2', dict(zip(('p0', 'p1', 'p2'), (now, task_id, user_id), strict=True)))
        try:
            result = json.dumps(self.execute(dict(row)), ensure_ascii=False)[:100000]
            status, error = 'success', None
        except Exception:
            log.exception('Scheduled task %s failed', task_id)
            status, result, error = 'failed', None, 'Task execution failed; check server logs.'
        with closing(connect()) as c, c:
            c.execute('UPDATE scheduled_task_runs SET status=:p0,result=:p1,error=:p2,finished_at=:p3 WHERE id=:p4 AND task_id=:p5', dict(zip(('p0', 'p1', 'p2', 'p3', 'p4', 'p5'), (status, result, error, datetime.now(timezone.utc).isoformat(), run_id, task_id), strict=True)))

        # Notify only after the execution result has been committed.
        try:
            from notifications.notification_manager import notify
            title = 'Scheduled task completed' if status == 'success' else 'Scheduled task failed'
            message = f"Task #{task_id}: {status}. Open Workflow Scheduler history for details."
            notification_id = notify(int(user_id), title, message, 'success' if status == 'success' else 'error')
            from notifications.telegram_delivery import deliver_scheduled
            delivery_status = deliver_scheduled(int(user_id), notification_id, row['name'], status, result)
            log.warning('Telegram delivery | task=%s | run=%s | status=%s', task_id, run_id, delivery_status)
        except Exception:
            log.exception('Notification failed for scheduled task %s', task_id)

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

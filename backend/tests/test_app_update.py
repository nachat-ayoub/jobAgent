from pathlib import Path
from types import SimpleNamespace
import subprocess
import time

from app.app_update import AppUpdate
from app import update_worker as worker
from test_profile import client, directory

BASE = "a"*40
TARGET = "b"*40
REMOTE = "https://github.com/nachat-ayoub/jobAgent.git"
ROUTE = "/api/profile/settings/app-update"


def test_authenticated_confirmed_exact_revision(client, directory, monkeypatch):
    up = client.app.state.app_update
    monkeypatch.setattr(up, "inspect", lambda:(BASE,REMOTE,{"PATH":"/usr/bin:/bin"}))
    monkeypatch.setattr(worker, "latest", lambda *args:TARGET)
    monkeypatch.setattr(worker, "release_version", lambda *args:"0.4.0")
    commands=[]
    def launch(args, **kwargs):
        commands.append(args)
        return subprocess.CompletedProcess(args,0,"","")
    monkeypatch.setattr(worker,"command",launch)
    assert client.get(ROUTE).json()["latest"] is None
    auth=client.headers.pop("X-JobAgent-Key")
    assert client.post(ROUTE+"/install",json={"revision":TARGET,"confirm":True}).status_code==401
    client.headers["X-JobAgent-Key"]=auth
    assert client.post(ROUTE+"/install",json={"revision":TARGET,"confirm":True}).status_code==409
    check=client.post(ROUTE+"/check",json={}).json()
    assert check["latest"]==TARGET and check["current"]==BASE and check["latest_version"]=="0.4.0"
    assert client.post(ROUTE+"/install",json={"revision":TARGET,"confirm":False}).status_code==422
    assert client.post(ROUTE+"/install",json={"revision":"c"*40,"confirm":True}).status_code==409
    assert not commands
    assert client.post(ROUTE+"/install",json={"revision":TARGET,"confirm":True},headers={"Origin":"https://foreign.test"}).status_code==403
    reply=client.post(ROUTE+"/install",json={"revision":TARGET,"confirm":True})
    assert reply.status_code==202
    assert len(commands)==1
    assert commands[0][0]==worker.SYSTEMD_RUN
    assert "--unit="+worker.UNIT in commands[0]
    assert commands[0][-3:]==[BASE,TARGET,REMOTE]
    assert client.post(ROUTE+"/install",json={"revision":TARGET,"confirm":True}).status_code==409
    assert client.post("/api/profile/settings/autostart",json={"enabled":False}).status_code==409
    assert client.get(ROUTE).json()["running"]


def test_development_refuses_update(client):
    assert client.get(ROUTE).json()["available"] is False


def fixture_worker(tmp_path, monkeypatch, *, fail=None, remote_changed=False):
    root=tmp_path/"repo";root.mkdir()
    workspace=tmp_path/"workspace";workspace.mkdir(mode=0o700)
    backup="backup-20261224T030000Z-deadbeef"
    calls=[]
    head=[BASE]
    monkeypatch.setattr(worker,"inspect",lambda *args:(head[0],REMOTE))
    monkeypatch.setattr(worker,"prerequisites",lambda *args:None)
    def git(root,env,*args,**kwargs):
        calls.append(("git",*args))
        if args==("rev-parse","FETCH_HEAD"):
            return "c"*40 if remote_changed else TARGET
        if args[0]=="merge":
            head[0]=TARGET
        if args==("rev-parse","HEAD"):
            return head[0]
        return ""
    monkeypatch.setattr(worker,"git",git)
    def command(args,**kwargs):
        calls.append(tuple(args))
        if args[-2:]==["backup","create"]:
            if fail=="backup":
                return subprocess.CompletedProcess(args,1,"","")
            p=workspace/"backups"/backup;p.mkdir(parents=True)
            (p/"manifest.json").write_text("{}")
            return subprocess.CompletedProcess(args,0,backup,"")
        if args[-1]=="update" and fail=="build":
            return subprocess.CompletedProcess(args,1,"","")
        return subprocess.CompletedProcess(args,0,"","")
    monkeypatch.setattr(worker,"command",command)
    class Reply:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,*args): return b'{"status":"ready"}'
    monkeypatch.setattr(worker,"build_opener",lambda *args:SimpleNamespace(open=lambda *args,**kwargs:Reply()))
    worker.worker(root,workspace,BASE,TARGET,REMOTE,env={"PATH":"/usr/bin:/bin"})
    return root,workspace,calls


def test_worker_success_order_and_backup(tmp_path,monkeypatch):
    root,workspace,calls=fixture_worker(tmp_path,monkeypatch)
    result=AppUpdate(workspace,False).last()
    assert result["state"]=="complete" and result["backup"].startswith("backup-")
    indexes=[next(i for i,c in enumerate(calls) if c==wanted) for wanted in [
        (worker.SYSTEMCTL,"--user","stop",worker.SERVICE),
        (str(root/"jobagent"),"backup","create"),
        ("git","merge","--ff-only","--no-edit",TARGET),
        (str(root/"jobagent"),"update"),
        (worker.SYSTEMCTL,"--user","start",worker.SERVICE)]]
    assert indexes==sorted(indexes)
    assert (workspace/worker.STATE).stat().st_mode&0o777==0o600


def test_worker_refuses_changed_remote_before_stop(tmp_path,monkeypatch):
    root,workspace,calls=fixture_worker(tmp_path,monkeypatch,remote_changed=True)
    assert AppUpdate(workspace,False).last()["state"]=="failed"
    assert not any("stop" in call for call in calls)
    assert not any("merge" in call for call in calls)


def test_worker_backup_failure_never_updates_and_restarts_old(tmp_path,monkeypatch):
    root,workspace,calls=fixture_worker(tmp_path,monkeypatch,fail="backup")
    assert AppUpdate(workspace,False).last()["state"]=="failed"
    assert not any("merge" in call for call in calls)
    assert (worker.SYSTEMCTL,"--user","start",worker.SERVICE) in calls


def test_worker_build_failure_preserves_backup_and_does_not_force_restore(tmp_path,monkeypatch):
    root,workspace,calls=fixture_worker(tmp_path,monkeypatch,fail="build")
    last=AppUpdate(workspace,False).last()
    assert last["state"]=="failed" and last["backup"]
    assert not any("restore" in c or "reset" in c for c in calls)
    assert (worker.SYSTEMCTL,"--user","start",worker.SERVICE) not in calls


def test_inspect_real_checkout_refuses_dirty_branch_and_unknown_origin(tmp_path):
    root=tmp_path/"repo";root.mkdir()
    env=worker.local_env()
    def git(*args):
        return subprocess.run([worker.GIT,*args],cwd=root,env=env,check=True,capture_output=True,text=True).stdout.strip()
    git("init","-b","main")
    (root/"file.txt").write_text("clean\n")
    git("add","file.txt")
    git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","-m","test")
    git("remote","add","origin","git@github.com:nachat-ayoub/jobAgent.git")
    assert worker.inspect(root,env)==(git("rev-parse","HEAD"),REMOTE)
    import pytest
    (root/"file.txt").write_text("changed\n")
    with pytest.raises(worker.UpdateError,match="local changes"): worker.inspect(root,env)
    git("checkout","--","file.txt")
    git("switch","-c","feature")
    with pytest.raises(worker.UpdateError,match="main branch"): worker.inspect(root,env)
    git("switch","main")
    git("remote","set-url","origin","file:///tmp/unsafe")
    with pytest.raises(worker.UpdateError,match="public GitHub"): worker.inspect(root,env)


def test_automatic_update_check_is_authenticated_cached_and_never_installs(client, monkeypatch):
    up = client.app.state.app_update
    monkeypatch.setattr(up, "inspect", lambda:(BASE,REMOTE,{"PATH":"/usr/bin:/bin"}))
    calls = []
    def latest(*args):
        calls.append(args)
        return TARGET
    monkeypatch.setattr(worker, "latest", latest)
    monkeypatch.setattr(worker, "release_version", lambda *args:"0.4.0")
    route = ROUTE + "/summary"
    auth = client.headers.pop("X-JobAgent-Key")
    assert client.get(route).status_code == 401
    client.headers["X-JobAgent-Key"] = auth
    assert client.get(route,headers={"Origin":"https://foreign.test"}).status_code == 403
    assert not calls
    first = client.get(route).json()
    assert first["latest"] == TARGET and first["latest_version"] == "0.4.0"
    assert client.get(route).json() == first
    assert len(calls) == 1
    assert not up.active()
    assert client.post(ROUTE+"/check",json={}).json()["latest"] == TARGET
    assert len(calls) == 2
    assert client.get(route).json()["latest"] == TARGET
    assert len(calls) == 2
    up.summary_checked = (time.monotonic()-601, first)
    assert client.get(route).json()["latest"] == TARGET
    assert len(calls) == 3


def test_remote_version_uses_only_validated_repo_and_revision(monkeypatch):
    calls = []
    class Reply:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,*args): return b'{"version":"0.4.0"}'
    def open_url(url, timeout):
        calls.append((url,timeout))
        return Reply()
    monkeypatch.setattr(worker,"build_opener",lambda *args:SimpleNamespace(open=open_url))
    assert worker.release_version(REMOTE, TARGET) == "0.4.0"
    assert calls == [("https://raw.githubusercontent.com/nachat-ayoub/jobAgent/"+TARGET+"/frontend/package.json",5)]
    assert worker.release_version("https://example.org/jobAgent.git", TARGET) is None
    assert worker.release_version(REMOTE, "../unsafe") is None
    assert len(calls) == 1

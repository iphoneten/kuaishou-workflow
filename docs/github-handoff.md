# GitHub上传交接

用户已选择私有仓库`kuaishou-workflow`。本地项目、技能和测试可以完成，GitHub授权由本人在电脑旁完成后才进行；不发送持续过期的授权码，也不在聊天中收集密码或token。

## 授权后执行

```bash
gh auth login --hostname github.com --git-protocol https --web --scopes workflow
gh auth status
gh api user --jq .login
```

只有读回准确GitHub账号后再创建仓库。先检查同名仓库及本地remote，避免把源码推到上游或覆盖用户已有项目；确认可见性保持私有。

```bash
git status --short
git remote -v
python scripts/scan_repository.py --tracked
python -m unittest discover -s tests -v
python -m ruff check src tests scripts

# <账号>必须取自认证查询结果；命令在授权之后执行
gh repo view <账号>/kuaishou-workflow
gh repo create <账号>/kuaishou-workflow --private --source . --remote origin --push
```

同名仓库已存在时不要盲目再次创建或强推，先确认其用途及当前远程内容。不存在时创建是预期路径。

## 必须读回

- 仓库URL、`isPrivate=true`和准确默认分支。
- 远程`main`提交SHA与本地`git rev-parse HEAD`一致。
- 该提交的GitHub Actions实际运行状态。配置文件存在不等于CI已通过。

```bash
gh repo view <账号>/kuaishou-workflow --json url,isPrivate,defaultBranchRef
git rev-parse HEAD
git ls-remote origin refs/heads/main
gh run list --branch main --limit 5
```

上传完成以以上读回结果为准；失败就保留本地提交和源码包，不伪称已同步。改变可见性、配置付费服务、创建定时发布或上传快手视频不属于这次仓库上传授权。

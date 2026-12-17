"""Offline, injected AWS clients only. No credential resolution or live client factory."""

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from botocore.stub import Stubber


def collect(clients, previous):
    inventory = {}
    runs = {}

    def pages(client, operation, key, **params):
        for page in client.get_paginator(operation).paginate(**params):
            yield from page.get(key, [])

    for provider, client in clients.items():
        batch = {}
        try:
            if provider == "ecs":
                for cluster in pages(client, "list_clusters", "clusterArns"):
                    batch[cluster] = dict(kind="Cluster")
                    for service in pages(
                        client, "list_services", "serviceArns", cluster=cluster
                    ):
                        result = client.describe_services(
                            cluster=cluster, services=[service]
                        )
                        if result.get("failures") or not result.get("services"):
                            raise ValueError
                        row = result["services"][0]
                        batch[service] = dict(
                            kind="ECS",
                            cluster=cluster,
                            tasks=row["desiredCount"],
                            targets=[
                                r["targetGroupArn"]
                                for r in row.get("loadBalancers", [])
                                if "targetGroupArn" in r
                            ],
                        )
            elif provider == "rds":
                for row in pages(client, "describe_db_instances", "DBInstances"):
                    batch[row["DBInstanceIdentifier"]] = dict(
                        kind="RDS", multi_az=row["MultiAZ"], engine=row["Engine"]
                    )
            elif provider == "ec2":
                for key, field, kind, op in [
                    ("Vpcs", "VpcId", "VPC", "describe_vpcs"),
                    ("Subnets", "SubnetId", "Subnet", "describe_subnets"),
                    ("SecurityGroups", "GroupId", "SG", "describe_security_groups"),
                ]:
                    for row in pages(client, op, key):
                        batch[row[field]] = dict(kind=kind, vpc=row["VpcId"])
            elif provider == "elbv2":
                for row in pages(client, "describe_load_balancers", "LoadBalancers"):
                    batch[row["LoadBalancerArn"]] = dict(
                        kind="ALB", vpc=row.get("VpcId")
                    )
                for row in pages(client, "describe_target_groups", "TargetGroups"):
                    batch[row["TargetGroupArn"]] = dict(
                        kind="Target", lbs=row.get("LoadBalancerArns", [])
                    )
            elif provider == "sqs":
                for url in pages(client, "list_queues", "QueueUrls"):
                    attrs = client.get_queue_attributes(
                        QueueUrl=url, AttributeNames=["RedrivePolicy"]
                    ).get("Attributes", {})
                    batch[url] = dict(kind="SQS", dlq=bool(attrs.get("RedrivePolicy")))
            else:
                raise ValueError
            runs[provider] = "COMPLETED"
            inventory.update(batch)
        except (BotoCoreError, ClientError, KeyError, ValueError) as exc:
            runs[provider] = (
                exc.response["Error"]["Code"]
                if isinstance(exc, ClientError)
                else type(exc).__name__
            )
    complete = all(v == "COMPLETED" for v in runs.values()) and len(runs) == 5
    return dict(
        status="COMPLETED" if complete else "PARTIAL",
        collectors=runs,
        inventory=inventory if complete else previous,
    )


def replay(graph, denied=False):
    # Stubber validates fixture shapes. The endpoint is loopback even if a stub is missing.
    clients = {}
    stubs = []
    session = boto3.Session(
        aws_access_key_id="offline",
        aws_secret_access_key="offline",
        region_name="eu-west-1",
    )
    nodes = graph["nodes"]

    def names(kind):
        return [n for n, v in nodes.items() if v["kind"] == kind]

    def targets(n, kind):
        return [e["dst"] for e in graph["edges"] if e["src"] == n and e["type"] == kind]

    for provider in ["ecs", "rds", "ec2", "elbv2", "sqs"]:
        client = session.client(provider, endpoint_url="http://127.0.0.1:1")
        clients[provider] = client
        stub = Stubber(client)
        add = stub.add_response
        if provider == "ecs":
            add("list_clusters", dict(clusterArns=names("Cluster")))
            for cluster in names("Cluster"):
                services = [
                    n for n in names("ECS") if cluster in targets(n, "belongs_to")
                ]
                add("list_services", dict(serviceArns=services), dict(cluster=cluster))
                for name in services:
                    lbs = (
                        [dict(targetGroupArn=name + "-tg")]
                        if name + "-tg" in nodes
                        else []
                    )
                    add(
                        "describe_services",
                        dict(
                            services=[
                                dict(
                                    desiredCount=nodes[name]["config"]["tasks"],
                                    loadBalancers=lbs,
                                )
                            ]
                        ),
                        dict(cluster=cluster, services=[name]),
                    )
        if provider == "rds":
            rows = [
                dict(
                    DBInstanceIdentifier=n,
                    MultiAZ=nodes[n]["config"]["multi_az"],
                    Engine="PostgreSQL",
                )
                for n in names("RDS")
            ]
            add("describe_db_instances", dict(DBInstances=rows[:1], Marker="next"))
            if denied:
                stub.add_client_error("describe_db_instances", "AccessDenied")
            else:
                add(
                    "describe_db_instances",
                    dict(DBInstances=rows[1:]),
                    dict(Marker="next"),
                )
        if provider == "ec2":
            add("describe_vpcs", dict(Vpcs=[dict(VpcId=n) for n in names("VPC")]))
            add(
                "describe_subnets",
                dict(
                    Subnets=[
                        dict(SubnetId=n, VpcId=targets(n, "located_in")[0])
                        for n in names("Subnet")
                    ]
                ),
            )
            add(
                "describe_security_groups",
                dict(
                    SecurityGroups=[
                        dict(GroupId=n, VpcId=targets(n, "located_in")[0])
                        for n in names("SG")
                    ]
                ),
            )
        if provider == "elbv2":
            add(
                "describe_load_balancers",
                dict(
                    LoadBalancers=[
                        dict(LoadBalancerArn=n, VpcId=targets(n, "located_in")[0])
                        for n in names("ALB")
                    ]
                ),
            )
            add(
                "describe_target_groups",
                dict(
                    TargetGroups=[
                        dict(
                            TargetGroupArn=n,
                            LoadBalancerArns=[
                                a for a in names("ALB") if n in targets(a, "routes_to")
                            ],
                        )
                        for n in names("Target")
                    ]
                ),
            )
        if provider == "sqs":
            add("list_queues", dict(QueueUrls=names("SQS")))
            for name in names("SQS"):
                add(
                    "get_queue_attributes",
                    dict(
                        Attributes={"RedrivePolicy": "demo"}
                        if targets(name, "redrives_to")
                        else {}
                    ),
                )
        stub.activate()
        stubs.append(stub)
    report = collect(clients, nodes)
    for stub in stubs:
        stub.assert_no_pending_responses()
    return report

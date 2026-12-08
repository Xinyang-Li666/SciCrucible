"""Local material dataset orchestration. Does not invoke models or network APIs."""
import argparse
import json
from pathlib import Path
import sys
from material_data.store import load,write,initialize,commit_batch,read_relations
from material_data.profiles import load_profile
from material_data.literature_adapter import adapt_literature,adapt_legacy_literature,build_review_inputs
from material_data.gate import make_request,stage_batch
from material_data.export import export_dataset
from research_review.safety import validate_output_target

ROOT=Path(__file__).resolve().parents[1]

def main():
    sys.stdout.reconfigure(encoding='utf-8');sys.stderr.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser();commands=parser.add_subparsers(dest='command',required=True)
    definitions={'prepare-experiment':['observation-package','profile','dataset','expected-catalog-sha256','output-dir'],'stage-experiment':['prepared','confirmation','output-dir'],'capabilities':[], 'prepare-calculation':['feedback-package','profile','dataset','expected-catalog-sha256','output-dir'], 'stage-calculation':['prepared','confirmation','output-dir'], 'query':['dataset'], 'init':['dataset','dataset-id','profile-version'],
                 'template':['profile','snapshot-id','output-dir'],
                 'prepare':['input','profile','mapping','evidence','source-root','output-dir'],
                 'prepare-review':['prepared','policy','output-dir'],
                 'review-cycle':['prepared','policy','settings','output-dir'],
                 'review-cycle-finish':['cycle','results','output-dir'],
                 'prepare-collection-review':['prepared','extraction-proof','mapping','publication-grant','output-dir'],
                 'stage-collection':['prepared','admission','output-dir'],
                 'reuse-review':['prepared','review-plan','prior-prepared','prior-plan','prior-results','settings','prior-settings','output-dir'],
                 'prepare-reference':['input','evidence','source-root','output-dir'],
                 'stage-reference':['prepared','output-dir'],
                 'export-reference':['packet','output-dir'],
                 'stage':['prepared','output-dir'],
                 'select-certified':['batch','dataset','existing-links','output-dir'],
                 'select-collection':['batch','dataset','omissions','output-dir'],
                 'stage-mp':['snapshot','profile','output-dir'],
                 'stage-relations':['input','dataset','evidence','source-root','output-dir'],
                 'export-relations':['dataset','output-dir'],
                 'commit':['batch','dataset','expected-catalog-sha256'],
                 'export':['dataset','output-dir'],
                 'legacy-export':['input','output-dir']}
    definitions={k:v for k,v in definitions.items() if k in {'init','template','prepare','stage','commit','export','query','capabilities'}}
    for name,fields in definitions.items():
        command=commands.add_parser(name)
        for field in fields:command.add_argument('--'+field,required=True)
        if name=='query':
            command.add_argument('--record-id',action='append',default=[])
            command.add_argument('--property',action='append',default=[])
            command.add_argument('--where',default='{}')
            command.add_argument('--columns',nargs='+',default=[])
            command.add_argument('--limit',type=int,required=True)
            command.add_argument('--max-chars',type=int,required=True)
            command.add_argument('--summary-only',action='store_true')
        if name=='stage':
            command.add_argument('--reviews')
            command.add_argument('--review-plan')
            command.add_argument('--review-results')
            command.add_argument('--comparison-policy')
        if name=='stage-reference':command.add_argument('--reviews')
        if name in ('prepare-collection-review','stage-collection'):command.add_argument('--review-proofs')
        if name=='prepare-collection-review':command.add_argument('--field-scope',help='Explicit approved isolation of nullable noncritical post-test fields; raw source and safety fields stay preserved')
        if name=='prepare-collection-review':command.add_argument('--review-regions',help='Source-bound original pages for review only; does not relabel the original extraction')
        if name in ('select-certified','select-collection'):command.add_argument('--record-id',action='append',required=True)
        if name=='export':
            command.add_argument('--requirements')
            command.add_argument('--view')
        if name=='prepare':
            command.add_argument('--legacy-materials',action='store_true')
            command.add_argument('--snapshot-id')
        if name=='prepare-review':
            command.add_argument('--programmatic-coverage',action='store_true')
            regions=command.add_mutually_exclusive_group()
            regions.add_argument('--render-pdf-regions',action='store_true')
            regions.add_argument('--source-regions',help='Reuse an existing source-regions.json after fingerprint validation; never render again')
            command.add_argument('--request-binding',choices=['bundle-v1'],help='Opt-in bundle-scoped dependency hashes; legacy global binding unchanged by default')
            command.add_argument('--review-options')
            command.add_argument('--blind-locator')
            command.add_argument('--blind-target-keys-only',action='store_true')
        if name=='review-cycle':
            command.add_argument('--coverage-inventory')
            command.add_argument('--compact-review', action='store_true')
            command.add_argument('--programmatic-coverage',action='store_true')
            command.add_argument('--prior-cycle')
            command.add_argument('--render-pdf-regions',action='store_true')
            command.add_argument('--review-options')
            command.add_argument('--blind-locator')
            command.add_argument('--blind-target-keys-only',action='store_true')
        if name=='review-cycle-finish':command.add_argument('--comparison-policy')
    args=parser.parse_args()
    try:
        if args.command=='capabilities':
            from material_data.query import capabilities
            result=capabilities()
        elif args.command=='query':
            from material_data.query import query_dataset
            result=query_dataset(args.dataset,record_ids=args.record_id,property_ids=args.property,where=json.loads(args.where),columns=args.columns,limit=args.limit,max_chars=args.max_chars,summary_only=args.summary_only)
        elif args.command=='prepare-experiment':
            from material_data.sources.experiment_adapter import prepare_experiment
            result=prepare_experiment(args.observation_package,load_profile(args.profile),args.dataset,args.expected_catalog_sha256,args.output_dir)
        elif args.command=='stage-experiment':
            from material_data.sources.experiment_adapter import stage_experiment
            result=stage_experiment(args.prepared,load(args.confirmation),args.output_dir)
        elif args.command=='prepare-calculation':
            from material_data.sources.llm_mc_adapter import prepare_calculation
            result=prepare_calculation(args.feedback_package,load_profile(args.profile),args.dataset,args.expected_catalog_sha256,args.output_dir)
        elif args.command=='stage-calculation':
            from material_data.sources.llm_mc_adapter import stage_calculation
            result=stage_calculation(args.prepared,load(args.confirmation),args.output_dir)
        elif args.command=='init':result=initialize(args.dataset,args.dataset_id,args.profile_version)
        elif args.command=='template':
            from material_data.field_rules import input_template
            profile=load_profile(args.profile)
            out=validate_output_target(args.output_dir,ROOT,[args.profile]);out.mkdir(parents=True)
            write(out/'input-template.json',input_template(profile,args.snapshot_id))
            write(out/'field-catalog.json',{'field_rules':profile['field_rules'],'property_rules':profile['property_rules'],'allowed_properties':profile['allowed_properties']})
            result={'status':'empty_template','scientific_facts_extracted':0,'model_execution':'not_run'}
        elif args.command=='prepare':
            out=validate_output_target(args.output_dir,ROOT,[args.input,args.profile,args.mapping,args.evidence,args.source_root])
            profile=load_profile(args.profile)
            if args.legacy_materials:
                if not args.snapshot_id:raise ValueError('Legacy adaptation requires --snapshot-id')
                adapted=adapt_legacy_literature(load(args.input),load(args.mapping),profile,args.snapshot_id)
            else:
                if args.snapshot_id:raise ValueError('--snapshot-id requires --legacy-materials')
                adapted=adapt_literature(load(args.input),load(args.mapping),profile)
            evidence={'source_root':str(Path(args.source_root).resolve()),'payload':load(args.evidence)}
            adapted['review_inputs']=build_review_inputs(adapted['records'],evidence['payload'],profile)
            request=make_request(adapted['records'],evidence,profile)
            prepared={**adapted,'profile':profile,'evidence':evidence}
            out.mkdir(parents=True)
            write(out/'prepared.json',prepared);write(out/'review-request.json',request)
            result={'status':'prepared','records':len(adapted['records']),'model_execution':'not_run'}
        elif args.command=='prepare-reference':
            from material_data.references import prepare_catalog
            out=validate_output_target(args.output_dir,ROOT,[args.input,args.evidence,args.source_root])
            prepared=prepare_catalog(load(args.input),{'source_root':str(Path(args.source_root).resolve()),'payload':load(args.evidence)})
            out.mkdir(parents=True);write(out/'reference-prepared.json',prepared);write(out/'review-request.json',prepared['request'])
            result={'status':'reference_prepared','entries':len(prepared['catalog']['entries']),'model_execution':'not_run'}
        elif args.command=='stage-reference':
            from material_data.references import stage_catalog
            result=stage_catalog(load(Path(args.prepared)/'reference-prepared.json'),load(args.reviews) if args.reviews else [],args.output_dir)
        elif args.command=='export-reference':
            from material_data.references import export_catalog
            result=export_catalog(args.packet,args.output_dir)
        elif args.command=='stage-mp':
            from material_data.sources.mp_adapter import stage_mp_batch
            result=stage_mp_batch(load(args.snapshot),load_profile(args.profile),args.output_dir)
        elif args.command=='select-certified':
            from material_data.certified_selection import stage_certified_selection
            result=stage_certified_selection(args.batch,args.dataset,args.record_id,load(args.existing_links),args.output_dir)
        elif args.command=='select-collection':
            from material_collection.selection import stage_selection
            result=stage_selection(args.batch,args.dataset,args.record_id,load(args.omissions),args.output_dir)
        elif args.command in ('prepare-collection-review','stage-collection'):
            from material_collection.admission import make_admission,evaluate_admission,attach_reviews,stage_collection
            prepared=load(Path(args.prepared)/'prepared.json')
            if args.command=='prepare-collection-review':
                extraction=load(args.extraction_proof);mapping=load(args.mapping)
                if args.field_scope:
                    from material_collection.input_contract import response_input
                    from material_collection.admission import prepare_collection_records
                    prepared=prepare_collection_records(response_input(extraction['receipt']['body']['result']['response']),
                        mapping,prepared['profile'],prepared['evidence'],load(args.field_scope))
                capsule=make_admission(prepared,extraction,mapping,load(args.publication_grant),
                    review_regions=load(args.review_regions) if args.review_regions else None)
            else:
                capsule=load(args.admission)
                if capsule['prepared']!=prepared:raise ValueError('Prepared data differs from frozen admission')
            if args.review_proofs:capsule=attach_reviews(capsule,load(args.review_proofs))
            checked=evaluate_admission(capsule)
            if args.command=='stage-collection':stage_collection(capsule,args.output_dir)
            else:
                anchor=Path(prepared['evidence']['source_root']);payload=prepared['evidence']['payload']
                sources=[anchor/d['source_path'] for d in payload['documents']]+[anchor/s['text_path'] for s in payload['parse_snapshots']]
                out=validate_output_target(args.output_dir,ROOT,[args.prepared,args.extraction_proof,args.mapping,args.publication_grant,*sources])
                out.mkdir(parents=True);write(out/'admission.json',capsule);write(out/'required-review-tasks.json',checked['required_tasks'])
                if args.field_scope:
                    write(out/'prepared.json',prepared);write(out/'extraction-proof.json',extraction)
                    write(out/'field-isolation-log.json',prepared['field_isolation_log'])
            result={key:len(checked[key]) for key in ('accepted','quarantined','excluded','candidate_errors','required_tasks')}
            result.update(model_execution='not_run',formal_publication_performed=False)
        elif args.command=='review-cycle':
            from material_data.review_cycle import prepare
            result=prepare(args,ROOT)
        elif args.command=='review-cycle-finish':
            from material_data.review_cycle import finish
            result=finish(args,ROOT)
        elif args.command=='prepare-review':
            from material_data.review_binding import make_plan,write_review_package
            from material_data.gate import _evaluate
            prepared=load(Path(args.prepared)/'prepared.json')
            inputs=[args.prepared,args.policy,prepared['evidence']['source_root']]
            if args.source_regions:inputs.append(args.source_regions)
            regions=load(args.source_regions) if args.source_regions else None
            if regions is not None:inputs.append(regions['root'])
            out=validate_output_target(args.output_dir,ROOT,inputs)
            readiness=_evaluate(prepared['records'],prepared['evidence'],[],prepared['profile'])
            if args.request_binding and readiness['excluded']:
                missing=[{'record_id':item['record']['record_id'],'fields':item['fields']} for item in readiness['excluded']]
                raise ValueError('Complete required source context before preparing review: '+json.dumps(missing,ensure_ascii=False))
            if args.render_pdf_regions:
                from material_data.review_regions import render_pdf_regions
                regions=render_pdf_regions(prepared['evidence'],out/'source-regions')
            plan=make_plan(prepared['records'],prepared['evidence'],prepared['profile'],load(args.policy),source_regions=regions,review_options=load(args.review_options) if args.review_options else None,blind_locator=load(args.blind_locator) if args.blind_locator else None,blind_target_keys_only=args.blind_target_keys_only,request_binding=args.request_binding,programmatic_coverage=args.programmatic_coverage)
            write_review_package(plan,prepared,out,precreated=args.render_pdf_regions)
            result={'status':'review_prepared','requests':len(plan['requests']),
                    'blocked':sum(bool(r['blocked_reason'] or r['deferred_reason']) for r in plan['requests']),
                    'model_execution':'not_run','execution_authorized':False}
        elif args.command=='reuse-review':
            from material_data.review_reuse import prepare_reuse
            prepared=load(Path(args.prepared)/'prepared.json')
            prior=load(Path(args.prior_prepared)/'prepared.json')
            input_paths=[args.prepared,args.review_plan,args.prior_prepared,args.prior_plan,args.prior_results,
                         args.settings,args.prior_settings,prepared['evidence']['source_root'],prior['evidence']['source_root']]
            plan=load(args.review_plan);prior_plan=load(args.prior_plan)
            for candidate in (plan,prior_plan):
                if candidate.get('source_regions'):input_paths.append(candidate['source_regions']['root'])
            out=validate_output_target(args.output_dir,ROOT,input_paths)
            reused=prepare_reuse(prepared,plan,prior,prior_plan,load(args.prior_results),load(args.settings),load(args.prior_settings))
            out.mkdir(parents=True)
            write(out/'reused-results.json',reused['results'])
            write(out/'pending-requests.json',reused['pending'])
            write(out/'held-requests.json',reused['held'])
            write(out/'reuse-report.json',reused['report'])
            result={key:reused['report'][key] for key in ('reused_count','pending_count','held_count','model_execution','execution_authorized')}
        elif args.command=='stage-relations':
            from material_data.relations import stage_relations
            evidence={'source_root':str(Path(args.source_root).resolve()),'payload':load(args.evidence)}
            result=stage_relations(load(args.input),args.dataset,evidence,args.output_dir)
        elif args.command=='export-relations':
            relations=read_relations(args.dataset)
            out=validate_output_target(args.output_dir,ROOT,[args.dataset]);out.mkdir(parents=True)
            write(out/'relations.json',relations)
            result={'relations':len(relations),'automatic_structure_equivalence':False}
            write(out/'manifest.json',result)
        elif args.command=='stage':
            prepared=load(Path(args.prepared)/'prepared.json')
            if bool(args.review_plan)!=bool(args.review_results):raise ValueError('--review-plan and --review-results must be supplied together')
            if args.reviews and args.review_plan:raise ValueError('Do not mix review protocols')
            if args.comparison_policy and not args.review_plan:raise ValueError('--comparison-policy requires original bound review plan/results')
            binding={'plan':load(args.review_plan),'results':load(args.review_results)} if args.review_plan else None
            if args.comparison_policy:binding['comparison_policy']=load(args.comparison_policy)
            result=stage_batch(prepared['records'],prepared['evidence'],load(args.reviews) if args.reviews else [],prepared['profile'],args.output_dir,review_binding=binding)
            result={key:len(value) for key,value in result.items()}
        elif args.command=='legacy-export':
            raw=load(args.input)
            if not isinstance(raw,dict) or not isinstance(raw.get('materials'),list):
                raise ValueError('Legacy export requires a materials array')
            out=validate_output_target(args.output_dir,ROOT,[args.input])
            out.mkdir(parents=True)
            write(out/'legacy.json',{'review_state':'not_reviewed','raw_data':raw})
            result={'status':'exported','review_state':'not_reviewed','materials':len(raw['materials'])}
        elif args.command=='commit':result=commit_batch(args.batch,args.dataset,args.expected_catalog_sha256)
        else:result=export_dataset(args.dataset,load(args.requirements) if args.requirements else {},args.output_dir,view=args.view)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False));return 0
    except (ValueError,TypeError,KeyError,IndexError,OSError) as exc:
        print(json.dumps({'status':'failed','code':type(exc).__name__,'details':str(exc)},ensure_ascii=False),file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
